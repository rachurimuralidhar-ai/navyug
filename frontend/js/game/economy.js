// Merge Empire — Shared Game Economy Logic
// Pure functions for building costs, production, merge rules, and offline accrual
// Mirrors backend economy engine for client-side prediction and UI

/**
 * Building catalog matching backend (from app/core/database.py)
 */
export const BUILDING_CATALOG = {
    gold_mine: {
        id: 'gold_mine',
        name: 'Gold Mine',
        description: 'Produces gold over time',
        base_cost: 50,
        base_production: 1.0,
        resource_type: 'gold',
        cost_multiplier: 1.15,
        production_multiplier: 1.2,
        max_level: 20,
        mergeable: true
    },
    lumber_mill: {
        id: 'lumber_mill',
        name: 'Lumber Mill',
        description: 'Produces gold from timber',
        base_cost: 100,
        base_production: 1.2,
        resource_type: 'gold',
        cost_multiplier: 1.15,
        production_multiplier: 1.2,
        max_level: 20,
        mergeable: true
    },
    stone_quarry: {
        id: 'stone_quarry',
        name: 'Stone Quarry',
        description: 'Produces gold from stone',
        base_cost: 250,
        base_production: 2.0,
        resource_type: 'gold',
        cost_multiplier: 1.15,
        production_multiplier: 1.2,
        max_level: 20,
        mergeable: true
    },
    factory: {
        id: 'factory',
        name: 'Factory',
        description: 'Produces gold at high rate',
        base_cost: 1000,
        base_production: 5.0,
        resource_type: 'gold',
        cost_multiplier: 1.15,
        production_multiplier: 1.2,
        max_level: 20,
        mergeable: true
    },
    bank: {
        id: 'bank',
        name: 'Bank',
        description: 'Produces gold from investments',
        base_cost: 5000,
        base_production: 12.0,
        resource_type: 'gold',
        cost_multiplier: 1.15,
        production_multiplier: 1.15,
        max_level: 20,
        mergeable: true
    }
};

/**
 * Upgrade catalog matching backend
 */
export const UPGRADE_CATALOG = {
    efficient_mining: {
        id: 'efficient_mining',
        name: 'Efficient Mining',
        description: 'Gold Mines produce 50% more',
        base_cost: 500,
        effect_type: 'production_multiplier',
        effect_value: 1.5,
        target_building_type: 'gold_mine',
        max_level: 1
    },
    advanced_forestry: {
        id: 'advanced_forestry',
        name: 'Advanced Forestry',
        description: 'Lumber Mills produce 50% more',
        base_cost: 1000,
        effect_type: 'production_multiplier',
        effect_value: 1.5,
        target_building_type: 'lumber_mill',
        max_level: 1
    },
    industrial_quarrying: {
        id: 'industrial_quarrying',
        name: 'Industrial Quarrying',
        description: 'Stone Quarries produce 50% more',
        base_cost: 2500,
        effect_type: 'production_multiplier',
        effect_value: 1.5,
        target_building_type: 'stone_quarry',
        max_level: 1
    },
    automation: {
        id: 'automation',
        name: 'Automation',
        description: 'Factories produce 50% more',
        base_cost: 10000,
        effect_type: 'production_multiplier',
        effect_value: 1.5,
        target_building_type: 'factory',
        max_level: 1
    },
    compound_interest: {
        id: 'compound_interest',
        name: 'Compound Interest',
        description: 'Banks produce 30% more',
        base_cost: 50000,
        effect_type: 'production_multiplier',
        effect_value: 1.3,
        target_building_type: 'bank',
        max_level: 1
    },
    cost_reduction: {
        id: 'cost_reduction',
        name: 'Cost Reduction',
        description: 'All buildings cost 15% less to build/merge',
        base_cost: 100000,
        effect_type: 'cost_reduction',
        effect_value: 0.85,
        target_building_type: null,
        max_level: 1
    },
    offline_bonus: {
        id: 'offline_bonus',
        name: 'Offline Bonus',
        description: 'Offline production cap increased to 72 hours',
        base_cost: 25000,
        effect_type: 'offline_cap_hours',
        effect_value: 72,
        target_building_type: null,
        max_level: 1
    }
};

/**
 * Calculate building cost for a given level
 * Formula: floor(base_cost * cost_multiplier^(level - 1))
 */
export function calculateBuildingCost(buildingType, level, ownedUpgrades = {}) {
    const building = BUILDING_CATALOG[buildingType];
    if (!building) return Infinity;

    let cost = building.base_cost * Math.pow(building.cost_multiplier, level - 1);
    cost = Math.floor(cost);

    // Apply cost reduction upgrade if owned
    if (ownedUpgrades.cost_reduction) {
        cost = Math.floor(cost * UPGRADE_CATALOG.cost_reduction.effect_value);
    }

    return cost;
}

/**
 * Calculate total cost to buy next building of a type
 * (accounts for how many you already own of that type)
 */
export function calculateNextBuildingCost(buildingType, ownedCount, ownedUpgrades = {}) {
    // First building is at level 1, each subsequent at next level
    // But in merge games, cost is based on the level of the building being created
    // For purchasing new base buildings, they start at level 1
    // Cost progression: each new building of same type costs more
    return calculateBuildingCost(buildingType, ownedCount + 1, ownedUpgrades);
}

/**
 * Calculate production rate for a building at a given level
 * Formula: base_production * production_multiplier^(level - 1)
 */
export function calculateProduction(buildingType, level, ownedUpgrades = {}) {
    const building = BUILDING_CATALOG[buildingType];
    if (!building) return 0;

    let production = building.base_production * Math.pow(building.production_multiplier, level - 1);

    // Apply building-specific upgrade
    const upgradeKey = getUpgradeForBuilding(buildingType);
    if (upgradeKey && ownedUpgrades[upgradeKey]) {
        production *= UPGRADE_CATALOG[upgradeKey].effect_value;
    }

    return production;
}

/**
 * Get the upgrade key that affects a specific building type
 */
function getUpgradeForBuilding(buildingType) {
    const mapping = {
        gold_mine: 'efficient_mining',
        lumber_mill: 'advanced_forestry',
        stone_quarry: 'industrial_quarrying',
        factory: 'automation',
        bank: 'compound_interest'
    };
    return mapping[buildingType];
}

/**
 * Calculate total production per second across all buildings
 */
export function calculateTotalProduction(buildings, ownedUpgrades = {}) {
    const totals = { gold: 0, gems: 0 };

    for (const building of buildings) {
        const prod = calculateProduction(building.type, building.level, ownedUpgrades);
        const buildingDef = BUILDING_CATALOG[building.type];
        if (buildingDef) {
            totals[buildingDef.resource_type] = (totals[buildingDef.resource_type] || 0) + prod;
        }
    }

    return totals;
}

/**
 * Check if two buildings can be merged
 * Rules: same type, same level, not same building, both <= max_level - 1
 */
export function canMerge(buildingA, buildingB) {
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
 * Apply merge: remove two buildings, return new merged building data
 */
export function applyMerge(buildingA, buildingB) {
    if (!canMerge(buildingA, buildingB)) {
        return { success: false, reason: 'Cannot merge these buildings' };
    }

    const newLevel = buildingA.level + 1;
    const catalog = BUILDING_CATALOG[buildingA.type];

    if (newLevel > catalog.max_level) {
        return { success: false, reason: 'Maximum level reached' };
    }

    // New building takes position of buildingB (target)
    return {
        success: true,
        merged: {
            id: buildingB.id, // Keep target's ID
            type: buildingA.type,
            level: newLevel,
            x: buildingB.x,
            y: buildingB.y,
            serverId: buildingB.serverId
        },
        removed: [buildingA.id, buildingB.id]
    };
}

/**
 * Calculate offline production gains
 * Capped at max hours (default 48, 72 with upgrade)
 */
export function calculateOfflineGains(productionPerSecond, lastSeenAt, now, ownedUpgrades = {}) {
    const maxHours = ownedUpgrades.offline_bonus ? 72 : 48;
    const maxSeconds = maxHours * 3600;

    let elapsed = (now - lastSeenAt) / 1000; // Convert to seconds
    elapsed = Math.max(0, Math.min(elapsed, maxSeconds));

    const gains = {};
    for (const [resource, rate] of Object.entries(productionPerSecond)) {
        gains[resource] = Math.floor(rate * elapsed);
    }

    return {
        gains,
        hours: elapsed / 3600,
        capped: elapsed >= maxSeconds
    };
}

/**
 * Format number for display
 */
export function formatNumber(num) {
    if (num >= 1e9) return (num / 1e9).toFixed(2) + 'B';
    if (num >= 1e6) return (num / 1e6).toFixed(2) + 'M';
    if (num >= 1e3) return (num / 1e3).toFixed(1) + 'K';
    return Math.floor(num).toString();
}

/**
 * Format building name for display
 */
export function formatBuildingName(type) {
    const building = BUILDING_CATALOG[type];
    return building ? building.name : type.split('_').map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(' ');
}