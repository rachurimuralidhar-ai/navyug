// Merge Empire — Phaser 3 Game Client
// Handles game board, buildings, merge logic (drag-drop + click), resource display, and backend sync

import { apiGetAuth, apiPostAuth, wsManager, showToast } from './api.js';
import { GameStateManager } from './game/state.js';
import { BUILDING_CATALOG, calculateBuildingCost, formatNumber, formatBuildingName } from './game/economy.js';
import { executeMerge, MERGE_ANIMATIONS, createParticleTexture } from './game/merge.js';

const BOARD_SIZE = 5;
const TILE_SIZE = 80;

class GameScene extends Phaser.Scene {
    constructor() {
        super('GameScene');
        this.stateManager = null;
        this.selectedBuilding = null;
        this.mergeMode = false;
        this.mergeBuffer = [];
        this.dragSource = null;
        this.dragLine = null;
        this.isMobile = false;
        this.buildingSprites = new Map(); // serverId -> { sprite, levelText }
        this.keys = {};
    }

    preload() {
        // Create procedural graphics for buildings
        this.createBuildingGraphics();
        this.createTileGraphics();
        createParticleTexture(this);
    }

    createBuildingGraphics() {
        const colors = {
            gold_mine: 0xffd700,
            lumber_mill: 0x8b7355,
            stone_quarry: 0xa0a0a0,
            factory: 0xff8c00,
            bank: 0x228b22
        };

        Object.entries(colors).forEach(([type, color]) => {
            const graphics = this.make.graphics({ x: 0, y: 0, add: false });
            graphics.fillStyle(color);
            graphics.fillRoundedRect(0, 0, 64, 64, 8);
            graphics.lineStyle(2, 0xffffff, 0.5);
            graphics.strokeRoundedRect(0, 0, 64, 64, 8);
            graphics.generateTexture(type, 64, 64);
            graphics.destroy();
        });

        // Level indicator background
        const levelBg = this.make.graphics({ x: 0, y: 0, add: false });
        levelBg.fillStyle(0x000000, 0.7);
        levelBg.fillRoundedRect(0, 0, 24, 20, 4);
        levelBg.generateTexture('level_bg', 24, 20);
        levelBg.destroy();
    }

    createTileGraphics() {
        const graphics = this.make.graphics({ x: 0, y: 0, add: false });
        graphics.fillStyle(0xe2e8f0);
        graphics.fillRoundedRect(0, 0, TILE_SIZE - 4, TILE_SIZE - 4, 8);
        graphics.lineStyle(2, 0xcbd5e0);
        graphics.strokeRoundedRect(0, 0, TILE_SIZE - 4, TILE_SIZE - 4, 8);
        graphics.generateTexture('tile', TILE_SIZE - 4, TILE_SIZE - 4);
        graphics.destroy();
    }

    async create() {
        this.cameras.main.setBackgroundColor('#f7fafc');
        this.isMobile = this.sys.game.device.os.android || this.sys.game.device.os.iOS;

        // Initialize grid
        this.grid = [];
        for (let x = 0; x < BOARD_SIZE; x++) {
            this.grid[x] = [];
            for (let y = 0; y < BOARD_SIZE; y++) {
                this.grid[x][y] = null;
            }
        }

        // Initialize state manager
        this.stateManager = new GameStateManager(this);
        window.gameStateManager = this.stateManager;

        // Draw board background
        this.drawBoard();

        // Load game state from backend
        await this.stateManager.load();

        // Set up input handlers
        this.setupInput();

        // Start production tick
        this.stateManager.startProductionTick(1000);

        // Periodic save to backend
        this.stateManager.startAutoSync(30000);

        // WebSocket for real-time updates
        this.setupWebSocket();

        // Listen for state events
        this.stateManager.scene.events.on('resourcesChanged', this.updateResourceDisplay, this);
        this.stateManager.scene.events.on('productionChanged', this.updateProductionDisplay, this);
        this.stateManager.scene.events.on('showOfflineGains', this.showOfflineGains, this);
        this.stateManager.scene.events.on('stateLoaded', () => this.events.emit('gameReady'));

        // Keyboard shortcuts
        this.setupKeyboard();
    }

    drawBoard() {
        const startX = (this.cameras.main.width - BOARD_SIZE * TILE_SIZE) / 2;
        const startY = (this.cameras.main.height - BOARD_SIZE * TILE_SIZE) / 2;

        this.boardContainer = this.add.container(startX, startY);
        this.tileSprites = [];

        for (let x = 0; x < BOARD_SIZE; x++) {
            this.tileSprites[x] = [];
            for (let y = 0; y < BOARD_SIZE; y++) {
                const tile = this.add.image(x * TILE_SIZE, y * TILE_SIZE, 'tile').setOrigin(0, 0);
                tile.setData('gridX', x);
                tile.setData('gridY', y);
                tile.setInteractive();
                tile.on('pointerdown', (pointer) => this.onTileClick(x, y, pointer));
                tile.on('pointerover', () => this.onTileHover(x, y, true));
                tile.on('pointerout', () => this.onTileHover(x, y, false));
                this.boardContainer.add(tile);
                this.tileSprites[x][y] = tile;
            }
        }
    }

    setupInput() {
        // Drag and drop for merging
        this.input.on('dragstart', (pointer, gameObject) => {
            if (gameObject.getData('isBuilding')) {
                this.onDragStart(gameObject, pointer);
            }
        });

        this.input.on('drag', (pointer, gameObject, dragX, dragY) => {
            if (gameObject.getData('isBuilding') && this.dragSource === gameObject) {
                this.onDrag(gameObject, pointer);
            }
        });

        this.input.on('dragend', (pointer, gameObject, dropped) => {
            if (gameObject.getData('isBuilding') && this.dragSource === gameObject) {
                this.onDragEnd(gameObject, pointer);
            }
        });

        // Global click to deselect
        this.input.on('pointerdown', (pointer) => {
            if (!this.mergeMode && this.selectedBuilding) {
                const hitBuilding = this.getBuildingAtPointer(pointer);
                if (!hitBuilding) {
                    this.deselectBuilding();
                }
            }
        });
    }

    setupKeyboard() {
        this.keys = {
            ESC: this.input.keyboard.addKey(Phaser.Input.Keyboard.KeyCodes.ESC),
            M: this.input.keyboard.addKey(Phaser.Input.Keyboard.KeyCodes.M),
            S: this.input.keyboard.addKey(Phaser.Input.Keyboard.KeyCodes.S),
            DELETE: this.input.keyboard.addKey(Phaser.Input.Keyboard.KeyCodes.DELETE),
            SPACE: this.input.keyboard.addKey(Phaser.Input.Keyboard.KeyCodes.SPACE)
        };

        this.keys.ESC.on('down', () => {
            if (this.mergeMode) this.exitMergeMode();
            else if (this.selectedBuilding) this.deselectBuilding();
            else {
                const buildMenu = document.getElementById('build-menu');
                if (buildMenu) buildMenu.style.display = 'none';
            }
        });

        this.keys.M.on('down', () => {
            if (this.selectedBuilding && !this.mergeMode) this.startMergeMode();
        });

        this.keys.S.on('down', () => {
            if (this.selectedBuilding) this.sellBuilding();
        });

        this.keys.DELETE.on('down', () => {
            if (this.selectedBuilding) this.sellBuilding();
        });

        this.keys.SPACE.on('down', () => {
            if (this.selectedBuilding && this.mergeMode) {
                // Quick merge with nearest valid building
                this.tryQuickMerge();
            }
        });
    }

    getBuildingAtPointer(pointer) {
        for (const [serverId, data] of this.buildingSprites) {
            const bounds = data.sprite.getBounds();
            if (bounds.contains(pointer.x, pointer.y)) {
                return data.sprite;
            }
        }
        return null;
    }

    onTileClick(x, y, pointer) {
        if (this.mergeMode) return;

        const existing = this.grid[x][y];
        if (existing) {
            const spriteData = this.buildingSprites.get(existing.serverId);
            if (spriteData) {
                this.selectBuilding(spriteData.sprite);
            }
        } else {
            this.openBuildMenu(x, y);
        }
    }

    onTileHover(x, y, isOver) {
        if (!this.dragSource) return;
        const tile = this.tileSprites[x][y];
        if (tile) {
            tile.setTint(isOver ? 0x90ee90 : 0xffffff);
        }
    }

    selectBuilding(buildingSprite) {
        if (this.selectedBuilding === buildingSprite) {
            this.deselectBuilding();
            return;
        }

        this.deselectBuilding();
        this.selectedBuilding = buildingSprite;

        // Add highlight effect
        buildingSprite.setTint(0x90ee90);
        buildingSprite.setScale(1.1);

        // Enable drag for merge
        buildingSprite.setDraggable(true);

        // Show building info in HUD
        this.updateBuildingInfo(buildingSprite);
    }

    deselectBuilding() {
        if (this.selectedBuilding) {
            this.selectedBuilding.clearTint();
            this.selectedBuilding.setScale(1);
            this.selectedBuilding.setDraggable(false);
            this.selectedBuilding = null;
        }
        this.mergeBuffer = [];
        this.updateBuildingInfo(null);
    }

    updateBuildingInfo(building) {
        const infoPanel = document.getElementById('building-info');
        if (!infoPanel) return;

        if (building) {
            const type = building.getData('type');
            const level = building.getData('level');
            const production = building.getData('production') || 0;
            const nextCost = calculateBuildingCost(type, level + 1, this.stateManager.ownedUpgrades);
            infoPanel.innerHTML = `
                <div class="info-title">${formatBuildingName(type)}</div>
                <div class="info-row">Level: <strong>${level}</strong></div>
                <div class="info-row">Production: <strong>${production.toFixed(1)}/s</strong></div>
                <div class="info-row">Next Level Cost: <strong>${formatNumber(nextCost)}</strong> Gold</div>
                <button class="btn btn-small" onclick="gameScene.startMergeMode()">Merge (M)</button>
                <button class="btn btn-small btn-danger" onclick="gameScene.sellBuilding()">Sell (Del)</button>
            `;
        } else {
            infoPanel.innerHTML = '<div class="info-placeholder">Select a building to see details</div>';
        }
    }

    startMergeMode() {
        if (!this.selectedBuilding) return;
        this.mergeMode = true;
        this.mergeBuffer = [this.selectedBuilding];
        this.selectedBuilding.setTint(0xffd700);
        this.selectedBuilding.setDraggable(false);
        showToast('Select another building of same type and level to merge (drag or click)', 'success');
    }

    tryQuickMerge() {
        if (!this.selectedBuilding || !this.mergeMode) return;

        const sourceType = this.selectedBuilding.getData('type');
        const sourceLevel = this.selectedBuilding.getData('level');
        const sourceX = this.selectedBuilding.getData('gridX');
        const sourceY = this.selectedBuilding.getData('gridY');

        // Find nearest valid merge target
        let nearest = null;
        let nearestDist = Infinity;

        for (const [serverId, data] of this.buildingSprites) {
            if (data.sprite === this.selectedBuilding) continue;
            const type = data.sprite.getData('type');
            const level = data.sprite.getData('level');
            if (type === sourceType && level === sourceLevel) {
                const dx = data.sprite.getData('gridX') - sourceX;
                const dy = data.sprite.getData('gridY') - sourceY;
                const dist = dx * dx + dy * dy;
                if (dist < nearestDist) {
                    nearestDist = dist;
                    nearest = data.sprite;
                }
            }
        }

        if (nearest) {
            this.attemptMerge(nearest);
        } else {
            showToast('No valid merge target found', 'error');
        }
    }

    onDragStart(building, pointer) {
        this.dragSource = building;
        building.setData('isDragging', true);
        building.setDepth(100);
        building.setTint(0xffd700);

        // Create drag line
        this.dragLine = this.add.graphics();
        this.dragLine.lineStyle(4, 0xffd700, 0.8);

        // Disable other buildings' drag while dragging
        for (const [_, data] of this.buildingSprites) {
            if (data.sprite !== building) {
                data.sprite.setDraggable(false);
            }
        }
    }

    onDrag(building, pointer) {
        if (!this.dragLine) return;

        const startX = building.x;
        const startY = building.y;

        this.dragLine.clear();
        this.dragLine.lineStyle(4, 0xffd700, 0.8);
        this.dragLine.beginPath();
        this.dragLine.moveTo(startX, startY);
        this.dragLine.lineTo(pointer.x, pointer.y);
        this.dragLine.strokePath();

        // Check hover over valid merge targets
        const sourceType = building.getData('type');
        const sourceLevel = building.getData('level');

        for (const [_, data] of this.buildingSprites) {
            const target = data.sprite;
            if (target === building) continue;

            const targetType = target.getData('type');
            const targetLevel = target.getData('level');

            const bounds = target.getBounds();
            const isValidTarget = (targetType === sourceType && targetLevel === sourceLevel);
            const isHovering = bounds.contains(pointer.x, pointer.y);

            if (isValidTarget) {
                target.setTint(isHovering ? 0x38b25d : 0x90ee90);
            }
        }
    }

    onDragEnd(building, pointer) {
        building.setData('isDragging', false);
        building.clearTint();
        building.setDepth(1);

        // Clean up drag line
        if (this.dragLine) {
            this.dragLine.destroy();
            this.dragLine = null;
        }

        // Re-enable drag on other buildings
        for (const [_, data] of this.buildingSprites) {
            if (data.sprite !== building) {
                data.sprite.setDraggable(true);
            }
        }

        // Check if dropped on valid target
        const sourceType = building.getData('type');
        const sourceLevel = building.getData('level');

        for (const [_, data] of this.buildingSprites) {
            const target = data.sprite;
            if (target === building) continue;

            const targetType = target.getData('type');
            const targetLevel = target.getData('level');

            const bounds = target.getBounds();
            if (bounds.contains(pointer.x, pointer.y)) {
                if (targetType === sourceType && targetLevel === sourceLevel) {
                    this.attemptMerge(target);
                    return;
                }
            }
        }

        // Not dropped on valid target
        if (this.mergeMode) {
            showToast('Invalid merge target', 'error');
        }
        this.dragSource = null;
    }

    attemptMerge(targetBuilding) {
        if (!this.mergeMode && !this.dragSource) return false;

        const source = this.dragSource || this.mergeBuffer[0];
        if (!source) return false;

        const sourceType = source.getData('type');
        const sourceLevel = source.getData('level');
        const targetType = targetBuilding.getData('type');
        const targetLevel = targetBuilding.getData('level');

        if (source === targetBuilding) {
            showToast('Cannot merge a building with itself', 'error');
            this.exitMergeMode();
            this.dragSource = null;
            return false;
        }

        if (sourceType !== targetType || sourceLevel !== targetLevel) {
            showToast('Can only merge same type and level buildings', 'error');
            this.exitMergeMode();
            this.dragSource = null;
            return false;
        }

        if (sourceLevel >= 20) {
            showToast('Maximum level reached', 'error');
            this.exitMergeMode();
            this.dragSource = null;
            return false;
        }

        // Get server IDs
        const sourceServerId = source.getData('serverId');
        const targetServerId = targetBuilding.getData('serverId');

        // Execute merge locally first for instant feedback
        const sourceData = this.stateManager.grid[source.getData('gridX')][source.getData('gridY')];
        const targetData = this.stateManager.grid[targetBuilding.getData('gridX')][targetBuilding.getData('gridY')];

        if (sourceData && targetData) {
            const localResult = this.stateManager.mergeBuildings(sourceData, targetData);

            if (localResult.success) {
                // Visual merge effect
                this.playMergeAnimation(source, targetBuilding, localResult.merged.level);

                // Remove both visually
                this.removeBuildingVisual(source);
                this.removeBuildingVisual(targetBuilding);

                // Add new merged building
                this.addBuildingVisual(
                    targetBuilding.getData('gridX'),
                    targetBuilding.getData('gridY'),
                    localResult.merged.type,
                    localResult.merged.level,
                    localResult.merged.serverId
                );

                showToast(`Merged into level ${localResult.merged.level}!`, 'success');
                this.updateResources();

                // Send to backend
                this.mergeBuildingsBackend(sourceServerId, targetServerId, localResult.merged);
            }
        }

        this.exitMergeMode();
        this.dragSource = null;
        return true;
    }

    async mergeBuildingsBackend(sourceId, targetId, mergedData) {
        try {
            await apiPostAuth('/building/merge', {
                target_id: targetId,
                source_id: sourceId
            });
        } catch (error) {
            showToast('Merge sync failed: ' + error.message, 'error');
            // Could implement rollback here
        }
    }

    playMergeAnimation(source, target, newLevel) {
        const targetX = target.x;
        const targetY = target.y;

        // Particle burst
        MERGE_ANIMATIONS.mergeBurst(this, targetX, targetY);

        // Level up text
        MERGE_ANIMATIONS.levelUpText(this, targetX, targetY - 30, newLevel);

        // Success flash
        MERGE_ANIMATIONS.successFlash(this, target);

        // Sound
        playMergeSound('merge');
        this.time.delayedCall(200, () => playMergeSound('levelUp'));
    }

    exitMergeMode() {
        this.mergeMode = false;
        this.mergeBuffer.forEach(b => {
            if (b && b.active) {
                b.clearTint();
                b.setDraggable(true);
            }
        });
        this.mergeBuffer = [];
    }

    async openBuildMenu(x, y) {
        const menu = document.getElementById('build-menu');
        if (!menu) return;

        menu.dataset.x = x;
        menu.dataset.y = y;
        menu.style.display = 'block';
    }

    async buyBuilding(type, x, y) {
        try {
            const result = await apiPostAuth('/building/buy', { building_type: type });

            if (result.building) {
                this.addBuildingVisual(x, y, result.building.type, result.building.level, result.building.id);
                this.updateResources();
                showToast(`Built ${formatBuildingName(type)}!`, 'success');
            }
            document.getElementById('build-menu').style.display = 'none';
        } catch (error) {
            showToast('Purchase failed: ' + error.message, 'error');
        }
    }

    // Called by global buyBuilding from ui.js for build menu
    buyBuildingFromMenu(type) {
        const menu = document.getElementById('build-menu');
        const x = parseInt(menu.dataset.x);
        const y = parseInt(menu.dataset.y);
        this.buyBuilding(type, x, y);
    }

    addBuildingVisual(x, y, type, level, serverId) {
        if (x < 0 || x >= BOARD_SIZE || y < 0 || y >= BOARD_SIZE) return null;
        if (this.grid[x][y]) return null;

        const startX = (this.cameras.main.width - BOARD_SIZE * TILE_SIZE) / 2;
        const startY = (this.cameras.main.height - BOARD_SIZE * TILE_SIZE) / 2;

        const building = this.add.image(
            startX + x * TILE_SIZE + TILE_SIZE / 2,
            startY + y * TILE_SIZE + TILE_SIZE / 2,
            type
        ).setDisplaySize(64, 64);

        building.setData('type', type);
        building.setData('level', level);
        building.setData('gridX', x);
        building.setData('gridY', y);
        building.setData('serverId', serverId);
        building.setData('production', this.calculateProduction(type, level));
        building.setData('isBuilding', true);
        building.setInteractive();
        building.setDraggable(true);

        building.on('pointerdown', (pointer) => {
            if (this.mergeMode || this.dragSource) {
                this.attemptMerge(building);
            } else {
                this.selectBuilding(building);
            }
        });

        // Level badge
        const levelText = this.add.text(
            building.x + 28, building.y + 28,
            level.toString(),
            { fontSize: '14px', fontStyle: 'bold', color: '#ffffff', stroke: '#000000', strokeThickness: 3 }
        ).setOrigin(0.5);

        this.grid[x][y] = { building, levelText, type, level, serverId };
        this.buildingSprites.set(serverId, { sprite: building, levelText });

        // Entrance animation
        building.setScale(0);
        this.tweens.add({
            targets: building,
            scale: 1,
            duration: 300,
            ease: 'Back.out'
        });

        // Add to state manager
        this.stateManager.addBuilding(type, level, x, y, serverId);

        return building;
    }

    removeBuildingVisual(building) {
        const x = building.getData('gridX');
        const y = building.getData('gridY');
        const serverId = building.getData('serverId');

        if (this.grid[x] && this.grid[x][y]) {
            if (this.grid[x][y].levelText) this.grid[x][y].levelText.destroy();
            this.grid[x][y] = null;
        }

        const spriteData = this.buildingSprites.get(serverId);
        if (spriteData) {
            spriteData.levelText?.destroy();
            this.buildingSprites.delete(serverId);
        }

        // Exit animation
        this.tweens.add({
            targets: building,
            scale: 0,
            alpha: 0,
            duration: 200,
            onComplete: () => building.destroy()
        });

        // Remove from state manager
        const stateBuilding = this.stateManager.getBuildingAt(x, y);
        if (stateBuilding) {
            this.stateManager.removeBuilding(stateBuilding);
        }
    }

    calculateProduction(type, level) {
        const catalog = BUILDING_CATALOG[type];
        if (!catalog) return 0;
        return catalog.base_production * Math.pow(catalog.production_multiplier, level - 1);
    }

    setupWebSocket() {
        const token = localStorage.getItem('access_token');
        if (!token) return;

        wsManager.connect(token, (msg) => {
            if (msg.type === 'resource_update') {
                this.updateResourceDisplay(msg.resources);
            } else if (msg.type === 'friend_online') {
                showToast(`${msg.username} came online`, 'success');
            } else if (msg.type === 'leaderboard_update') {
                this.events.emit('leaderboardUpdate', msg.data);
            }
        });
    }

    sellBuilding() {
        if (!this.selectedBuilding) return;
        // TODO: Implement sell endpoint
        showToast('Sell not yet implemented', 'error');
    }

    updateResources() {
        this.stateManager.refreshResources();
    }

    updateResourceDisplay(resources) {
        if (resources) {
            const goldEl = document.getElementById('gold-count');
            const gemEl = document.getElementById('gem-count');
            if (goldEl) goldEl.textContent = formatNumber(resources.gold || 0);
            if (gemEl) gemEl.textContent = formatNumber(resources.gems || 0);
        }
    }

    updateProductionDisplay(production) {
        if (production) {
            const prodEl = document.getElementById('production-display');
            if (prodEl) {
                prodEl.innerHTML = `
                    <span>Gold: <strong>${production.gold.toFixed(1)}/s</strong></span>
                    <span>Gems: <strong>${production.gems.toFixed(2)}/s</strong></span>
                `;
            }
        }
    }

    showOfflineGains(data) {
        const { gains, hours } = data;
        const modal = document.getElementById('offline-modal');
        const content = document.getElementById('offline-gains-content');
        if (modal && content) {
            content.innerHTML = `
                <p>You were away for ${hours.toFixed(1)} hours.</p>
                <div class="offline-gains">
                    ${gains.gold > 0 ? `<div class="offline-gain-item"><span class="offline-gain-label">Gold</span><span class="offline-gain-value">+${formatNumber(gains.gold)}</span></div>` : ''}
                    ${gains.gems > 0 ? `<div class="offline-gain-item"><span class="offline-gain-label">Gems</span><span class="offline-gain-value">+${formatNumber(gains.gems)}</span></div>` : ''}
                </div>
            `;
            modal.classList.add('show');
        }
    }

    closeOfflineModal() {
        const modal = document.getElementById('offline-modal');
        if (modal) modal.classList.remove('show');
    }
}

// Global game scene reference
let gameScene = null;

function gameInit() {
    const config = {
        type: Phaser.AUTO,
        parent: 'phaser-canvas-container',
        canvas: document.getElementById('phaser-canvas'),
        width: window.innerWidth,
        height: window.innerHeight - 60,
        backgroundColor: '#f7fafc',
        scale: {
            mode: Phaser.Scale.RESIZE,
            autoCenter: Phaser.Scale.CENTER_BOTH
        },
        scene: [GameScene],
        physics: {
            default: 'arcade',
            arcade: { debug: false }
        }
    };

    const game = new Phaser.Game(config);

    game.events.on('ready', () => {
        gameScene = game.scene.getScene('GameScene');
        window.gameScene = gameScene;
    });

    // Also check if scene is already created or booting
    setTimeout(() => {
        if (!window.gameScene && game.scene.getScene('GameScene')) {
            gameScene = game.scene.getScene('GameScene');
            window.gameScene = gameScene;
        }
    }, 500);

    // Handle resize
    window.addEventListener('resize', () => {
        if (game.scale) {
            game.scale.resize(window.innerWidth, window.innerHeight - 60);
        }
    });
}

// Expose for HTML onclick handlers and ES modules
window.gameInit = gameInit;
window.gameScene = null;
window.buyBuilding = function(type) {
    const menu = document.getElementById('build-menu');
    if (menu && gameScene) {
        const x = parseInt(menu.dataset.x);
        const y = parseInt(menu.dataset.y);
        gameScene.buyBuilding(type, x, y);
    }
};
window.closeOfflineModal = function() {
    if (gameScene) gameScene.closeOfflineModal();
};

export { gameInit, gameScene };

// Merge sound stub
function playMergeSound(type) {
    console.log(`[Sound] Playing: ${type}`);
}