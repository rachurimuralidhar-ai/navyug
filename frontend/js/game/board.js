// Board scene in Phaser 3
class BoardScene extends Phaser.Scene {
    constructor() {
        super('BoardScene');
    }

    preload() {
        // Preload assets
        this.load.image('tile', '/assets/tiles/tile.png');
        this.load.spritesheet('building', '/assets/buildings/building.png', { frameWidth: 64, frameHeight: 64 });
    }

    create() {
        this.tiles = this.physics.add.staticGroup();
        this.buildings = this.physics.add.group();
        this.selectedBuilding = null;
        this.isMerging = false;
        this.mergeBuffer = [];

        // Create grid of 10x10 tiles
        const gridSize = 10;
        const tileSize = 64;
        for (let x = 0; x < gridSize; x++) {
            for (let y = 0; y < gridSize; y++) {
                const tile = this.tiles.create(x * tileSize, y * tileSize, 'tile').setOrigin(0, 0);
                tile.setDisplaySize(tileSize, tileSize);
            }
        }

        // Add some initial buildings
        this.addBuilding(2, 3, 'miner');
        this.addBuilding(5, 4, 'factory');
        this.addBuilding(7, 2, 'miner');
        this.addBuilding(3, 5, 'bank');
    }

    update(time, delta) {
        // Handle merge logic
        if (this.isMerging && this.mergeBuffer.length >= 2) {
            // Check if we have at least 2 buildings of same type and level
            const mergeInfo = this.findMergeCandidate();
            if (mergeInfo && mergeInfo.count >= 2) {
                // Merge them into one building of next level
                const targetLevel = mergeInfo.level + 1;
                const buildingType = mergeInfo.type;

                // Remove the merged buildings
                this.mergeBuffer.forEach(b => this.buildings.remove(b));

                // Create new merged building
                const newBuilding = this.addBuilding(mergeInfo.x, mergeInfo.y, buildingType, targetLevel);

                // Success message or sound
                console.log(`Merged ${mergeInfo.count} ${buildingType} buildings into level ${targetLevel}`);
            }
        }
    }

    addBuilding(x, y, type, level = 1) {
        const tileSize = 64;
        const gridSize = 10;
        const xPos = x * tileSize;
        const yPos = y * tileSize;

        // Check if building can be placed (no overlap with existing buildings)
        const canPlace = !this.getBuildingAt(x, y);

        if (!canPlace) return null;

        const building = this.physics.add.sprite(xPos, yPos, 'building');
        building.setOrigin(0, 0);
        building.setDisplaySize(tileSize * 0.8, tileSize * 0.8);
        building.setData('type', type);
        building.setData('level', level);
        building.setData('x', x);
        building.setData('y', y);

        // Add click event to select building
        building.setInteractive();
        building.on('pointerdown', () => this.selectBuilding(building));

        this.buildings.add(building);
        return building;
    }

    getBuildingAt(x, y) {
        const tileSize = 64;
        const gridSize = 10;
        const xPos = Math.floor(x / tileSize);
        const yPos = Math.floor(y / tileSize);

        for (const building of this.buildings.children) {
            if (building.getData('x') === xPos && building.getData('y') === yPos) {
                return building;
            }
        }
        return null;
    }

    selectBuilding(building) {
        if (this.selectedBuilding) {
            this.buildings.removeClass(building, 'highlight');
            this.selectedBuilding.setVisible(false);
        }

        if (building) {
            this.selectedBuilding = building;
            this.buildings.addClass(building, 'highlight');
            this.selectedBuilding.setVisible(true);

            // Check if we can merge with another building
            if (this.isMerging) {
                this.mergeBuffer.push(building);
                if (this.mergeBuffer.length >= 2) {
                    // Try to merge
                    this.attemptMerge();
                }
            }
        }
    }

    attemptMerge() {
        if (this.mergeBuffer.length < 2) return;

        // Find all unique pairs that can merge
        const candidates = {};
        for (const building of this.mergeBuffer) {
            const key = `${building.getData('type')}|${building.getData('level')}`;
            if (!candidates[key]) candidates[key] = [];
            candidates[key].push(building);
        }

        // Check each group for merge eligibility
        for (const [key, buildings] of Object.entries(candidates)) {
            const [type, level] = key.split('|');
            if (buildings.length >= 2) {
                // Merge them into one building of level + 1
                this.isMerging = false;
                this.mergeBuffer = [];

                // Find best position for merged building
                const positions = buildings.map(b => ({x: b.getData('x'), y: b.getData('y')}));
                const targetPos = this.findBestMergePosition(positions);

                if (targetPos) {
                    // Remove all merged buildings
                    buildings.forEach(b => this.buildings.remove(b));

                    // Create new merged building
                    const newLevel = level + 1;
                    const newBuilding = this.addBuilding(targetPos.x, targetPos.y, type, newLevel);
                    if (newBuilding) {
                        console.log(`Merged ${buildings.length} ${type} buildings into level ${newLevel}`);
                    }
                }
            }
        }
    }

    findBestMergePosition(positions) {
        // Simple logic: find empty tile with most adjacent buildings
        const gridSize = 10;
        let bestPos = null;
        let bestScore = -1;

        for (let x = 0; x < gridSize; x++) {
            for (let y = 0; y < gridSize; y++) {
                let score = 0;
                // Count adjacent buildings (up, down, left, right)
                for (const [dx, dy] of [[-1,0],[1,0],[0,-1],[0,1]]) {
                    const nx = x + dx;
                    const ny = y + dy;
                    if (nx >= 0 && nx < gridSize && ny >= 0 && ny < gridSize) {
                        if (this.getBuildingAt(nx, ny)) score++;
                    }
                }
                if (score > bestScore) {
                    bestScore = score;
                    bestPos = {x, y};
                }
            }
        }
        return bestPos;
    }

    findMergeCandidate() {
        // Find buildings of same type and level
        const groups = {};
        for (const building of this.buildings.children) {
            const type = building.getData('type');
            const level = building.getData('level');
            const key = `${type}|${level}`;

            if (!groups[key]) groups[key] = [];
            groups[key].push(building);
        }

        // Find group with at least 2 buildings
        for (const [key, buildings] of Object.entries(groups)) {
            if (buildings.length >= 2) {
                const [type, level] = key.split('|');
                return {type, level: parseInt(level), count: buildings.length, x: buildings[0].getData('x'), y: buildings[0].getData('y')};
            }
        }

        return null;
    }
}