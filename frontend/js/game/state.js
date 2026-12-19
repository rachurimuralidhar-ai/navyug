// Merge Empire — Game State Management
// Handles local state, backend sync, and offline progress

import { apiGetAuth, apiPostAuth, wsManager, showToast } from '../api.js';
import { calculateTotalProduction, calculateOfflineGains, formatNumber, BUILDING_CATALOG } from './economy.js';

const BOARD_SIZE = 5;

export class GameStateManager {
    constructor(scene) {
        this.scene = scene;
        this.buildings = [];
        this.grid = this.createEmptyGrid();
        this.resources = { gold: 0, gems: 0 };
        this.productionPerSecond = { gold: 0, gems: 0 };
        this.ownedUpgrades = {};
        this.lastSyncTime = 0;
        this.version = 1;
        this.isLoading = false;
        this.syncInterval = null;
        this.productionInterval = null;
    }

    createEmptyGrid() {
        const grid = [];
        for (let x = 0; x < BOARD_SIZE; x++) {
            grid[x] = [];
            for (let y = 0; y < BOARD_SIZE; y++) {
                grid[x][y] = null;
            }
        }
        return grid;
    }

    /**
     * Load game state from backend
     */
    async load() {
        if (this.isLoading) return;
        this.isLoading = true;

        try {
            const state = await apiGetAuth('/game_state/sync');

            // Update resources
            if (state.total_resources) {
                this.resources = { ...state.total_resources };
                this.updateResourceDisplay();
            }

            // Update production
            if (state.production_per_second) {
                this.productionPerSecond = { ...state.production_per_second };
                this.updateProductionDisplay();
            }

            // Show offline gains
            if (state.offline_gained && (state.offline_gained.gold > 0 || state.offline_gained.gems > 0)) {
                this.showOfflineGains(state.offline_gained, state.offline_hours);
            }

            // Load buildings
            if (state.buildings && Array.isArray(state.buildings)) {
                this.clearBoard();
                for (const b of state.buildings) {
                    this.addBuildingLocal(b);
                }
            }

            // Apply upgrades
            if (state.upgrades) {
                this.ownedUpgrades = { ...state.upgrades };
            }

            this.version = state.version || 1;
            this.lastSyncTime = Date.now();

            // Recalculate production from buildings
            this.recalculateProduction();

            this.scene.events.emit('stateLoaded', this.getStateSnapshot());

        } catch (error) {
            console.error('Failed to load game state:', error);
            showToast('Failed to load game', 'error');
        } finally {
            this.isLoading = false;
        }
    }

    /**
     * Save game state to backend
     */
    async save() {
        const buildings = this.getBuildingsForSave();

        try {
            await apiPostAuth('/game_state/save', {
                buildings,
                upgrades: this.ownedUpgrades,
                inventory: {},
                achievements: [],
                missions: {},
                friends: []
            });
            this.lastSyncTime = Date.now();
            return true;
        } catch (error) {
            console.error('Save failed:', error);
            showToast('Save failed: ' + error.message, 'error');
            return false;
        }
    }

    /**
     * Get buildings array formatted for backend save
     */
    getBuildingsForSave() {
        return this.buildings.map(b => ({
            id: b.serverId,
            type: b.type,
            level: b.level,
            x: b.x,
            y: b.y
        }));
    }

    /**
     * Recalculate total production from current buildings
     */
    recalculateProduction() {
        const totals = calculateTotalProduction(this.buildings, this.ownedUpgrades);
        this.productionPerSecond = totals;
        this.updateProductionDisplay();
    }

    /**
     * Add a building to local state (from backend load)
     */
    addBuildingLocal(buildingData) {
        if (buildingData.x < 0 || buildingData.x >= BOARD_SIZE ||
            buildingData.y < 0 || buildingData.y >= BOARD_SIZE) return;
        if (this.grid[buildingData.x][buildingData.y]) return;

        const building = {
            id: buildingData.id || `local_${Date.now()}_${Math.random()}`,
            serverId: buildingData.id,
            type: buildingData.type,
            level: buildingData.level,
            x: buildingData.x,
            y: buildingData.y,
            production: this.calculateBuildingProduction(buildingData.type, buildingData.level)
        };

        this.grid[buildingData.x][buildingData.y] = building;
        this.buildings.push(building);
        return building;
    }

    /**
     * Add a building to local state (from player action)
     */
    addBuilding(type, level, x, y, serverId) {
        if (x < 0 || x >= BOARD_SIZE || y < 0 || y >= BOARD_SIZE) return null;
        if (this.grid[x][y]) return null;

        const building = {
            id: serverId || `local_${Date.now()}_${Math.random()}`,
            serverId: serverId,
            type: type,
            level: level,
            x: x,
            y: y,
            production: this.calculateBuildingProduction(type, level)
        };

        this.grid[x][y] = building;
        this.buildings.push(building);

        // Recalculate production
        this.recalculateProduction();

        return building;
    }

    /**
     * Remove a building from local state
     */
    removeBuilding(building) {
        if (!building) return false;

        // Remove from grid
        if (this.grid[building.x] && this.grid[building.x][building.y] === building) {
            this.grid[building.x][building.y] = null;
        }

        // Remove from buildings array
        const idx = this.buildings.indexOf(building);
        if (idx > -1) {
            this.buildings.splice(idx, 1);
        }

        // Recalculate production
        this.recalculateProduction();

        return true;
    }

    /**
     * Merge two buildings (local state update)
     */
    mergeBuildings(source, target) {
        if (!this.validateMerge(source, target)) {
            return { success: false, reason: 'Invalid merge' };
        }

        const newLevel = source.level + 1;

        // Remove both buildings
        this.removeBuilding(source);
        this.removeBuilding(target);

        // Add merged building at target position
        const merged = this.addBuilding(target.type, newLevel, target.x, target.y, target.serverId);

        return {
            success: true,
            merged: {
                id: merged.id,
                serverId: merged.serverId,
                type: merged.type,
                level: merged.level,
                x: merged.x,
                y: merged.y
            },
            removed: [source.id, target.id]
        };
    }

    /**
     * Validate merge locally
     */
    validateMerge(buildingA, buildingB) {
        if (!buildingA || !buildingB) return false;
        if (buildingA.id === buildingB.id) return false;
        if (buildingA.type !== buildingB.type) return false;
        if (buildingA.level !== buildingB.level) return false;

        const catalog = BUILDING_CATALOG[buildingA.type];
        if (!catalog || !catalog.mergeable) return false;
        if (buildingA.level >= catalog.max_level) return false;

        return true;
    }

    /**
     * Calculate production for a building type/level
     */
    calculateBuildingProduction(type, level) {
        const building = BUILDING_CATALOG[type];
        if (!building) return 0;
        return building.base_production * Math.pow(building.production_multiplier, level - 1);
    }

    /**
     * Get building at grid position
     */
    getBuildingAt(x, y) {
        if (x < 0 || x >= BOARD_SIZE || y < 0 || y >= BOARD_SIZE) return null;
        return this.grid[x][y];
    }

    /**
     * Get all buildings
     */
    getAllBuildings() {
        return [...this.buildings];
    }

    /**
     * Update resources from backend
     */
    async refreshResources() {
        try {
            const state = await apiGetAuth('/game_state/sync');
            if (state.total_resources) {
                this.resources = { ...state.total_resources };
                this.updateResourceDisplay();
            }
            if (state.production_per_second) {
                this.productionPerSecond = { ...state.production_per_second };
                this.updateProductionDisplay();
            }
        } catch (error) {
            console.error('Failed to refresh resources:', error);
        }
    }

    /**
     * Show offline gains modal
     */
    showOfflineGains(gains, hours) {
        this.scene.events.emit('showOfflineGains', { gains, hours });
    }

    /**
     * Update resource display in UI
     */
    updateResourceDisplay() {
        this.scene.events.emit('resourcesChanged', this.resources);
    }

    /**
     * Update production display in UI
     */
    updateProductionDisplay() {
        this.scene.events.emit('productionChanged', this.productionPerSecond);
    }

    /**
     * Get state snapshot for UI
     */
    getStateSnapshot() {
        return {
            buildings: this.getAllBuildings(),
            resources: this.resources,
            productionPerSecond: this.productionPerSecond,
            ownedUpgrades: this.ownedUpgrades,
            version: this.version
        };
    }

    /**
     * Start periodic sync with backend
     */
    startAutoSync(intervalMs = 30000) {
        if (this.syncInterval) clearInterval(this.syncInterval);
        this.syncInterval = setInterval(() => this.save(), intervalMs);
    }

    /**
     * Stop periodic sync
     */
    stopAutoSync() {
        if (this.syncInterval) {
            clearInterval(this.syncInterval);
            this.syncInterval = null;
        }
    }

    /**
     * Start production tick (local resource accumulation)
     */
    startProductionTick(intervalMs = 1000) {
        if (this.productionInterval) clearInterval(this.productionInterval);
        this.productionInterval = setInterval(() => this.tickProduction(), intervalMs);
    }

    /**
     * Production tick - accumulate resources locally
     */
    tickProduction() {
        const deltaGold = this.productionPerSecond.gold / 1000; // per second to per ms
        const deltaGems = this.productionPerSecond.gems / 1000;

        this.resources.gold += deltaGold;
        this.resources.gems += deltaGems;

        // Update display every 10 ticks (roughly)
        if (Math.random() < 0.1) {
            this.updateResourceDisplay();
        }
    }

    /**
     * Stop production tick
     */
    stopProductionTick() {
        if (this.productionInterval) {
            clearInterval(this.productionInterval);
            this.productionInterval = null;
        }
    }

    /**
     * Cleanup
     */
    destroy() {
        this.stopAutoSync();
        this.stopProductionTick();
        if (wsManager) wsManager.close();
    }
}

/**
 * Singleton instance (for non-scene access)
 */
let globalStateManager = null;

export function getGlobalStateManager() {
    return globalStateManager;
}

export function setGlobalStateManager(manager) {
    globalStateManager = manager;
}