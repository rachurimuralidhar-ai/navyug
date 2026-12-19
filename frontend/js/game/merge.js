// Merge Empire — Shared Merge Logic
// Pure functions for merge validation, animations, and visual effects

import { canMerge as canMergeLogic, applyMerge as applyMergeLogic, BUILDING_CATALOG } from './economy.js';

/**
 * Merge result with visual data
 */
export class MergeResult {
    constructor(success, data = {}) {
        this.success = success;
        this.merged = data.merged || null;
        this.removed = data.removed || [];
        this.reason = data.reason || '';
        this.effects = data.effects || [];
    }
}

/**
 * Validate if a merge is possible between two buildings
 */
export function validateMerge(buildingA, buildingB) {
    return canMergeLogic(buildingA, buildingB);
}

/**
 * Execute a merge and return result with visual effect data
 */
export function executeMerge(buildingA, buildingB) {
    const result = applyMergeLogic(buildingA, buildingB);

    if (!result.success) {
        return new MergeResult(false, { reason: result.reason });
    }

    // Add visual effect data
    const effectData = {
        ...result,
        effects: [
            {
                type: 'merge_flash',
                x: buildingB.x,
                y: buildingB.y,
                level: result.merged.level
            },
            {
                type: 'level_up',
                x: buildingB.x,
                y: buildingB.y,
                newLevel: result.merged.level
            }
        ]
    };

    return new MergeResult(true, effectData);
}

/**
 * Get merge preview data (for showing what would happen)
 */
export function getMergePreview(buildingA, buildingB) {
    if (!validateMerge(buildingA, buildingB)) {
        return null;
    }

    const catalog = BUILDING_CATALOG[buildingA.type];
    const newLevel = buildingA.level + 1;

    return {
        canMerge: true,
        newLevel,
        newProduction: calculateProduction(buildingA.type, newLevel),
        currentProduction: calculateProduction(buildingA.type, buildingA.level) * 2,
        costSavings: calculateBuildingCost(buildingA.type, newLevel) - calculateBuildingCost(buildingA.type, buildingA.level) * 2
    };
}

/**
 * Calculate production for preview (import from economy)
 */
function calculateProduction(type, level) {
    const building = BUILDING_CATALOG[type];
    if (!building) return 0;
    return building.base_production * Math.pow(building.production_multiplier, level - 1);
}

function calculateBuildingCost(type, level) {
    const building = BUILDING_CATALOG[type];
    if (!building) return Infinity;
    return Math.floor(building.base_cost * Math.pow(building.cost_multiplier, level - 1));
}

/**
 * Merge animation presets for Phaser
 */
export const MERGE_ANIMATIONS = {
    // Particle burst at merge point
    mergeBurst: (scene, x, y, color = 0xffd700) => {
        const particles = scene.add.particles(0, 0, 'particle', {
            x: x,
            y: y,
            speed: { min: 50, max: 200 },
            angle: { min: 0, max: 360 },
            scale: { start: 0.5, end: 0 },
            lifespan: 800,
            quantity: 15,
            tint: color,
            blendMode: 'ADD'
        });

        scene.time.delayedCall(1000, () => particles.destroy());
        return particles;
    },

    // Level up text animation
    levelUpText: (scene, x, y, level, color = 0xffffff) => {
        const text = scene.add.text(x, y, `LEVEL ${level}!`, {
            fontSize: '24px',
            fontStyle: 'bold',
            color: '#' + color.toString(16).padStart(6, '0'),
            stroke: '#000000',
            strokeThickness: 4
        }).setOrigin(0.5);

        scene.tweens.add({
            targets: text,
            y: y - 60,
            alpha: 0,
            scale: 1.5,
            duration: 1000,
            ease: 'Power2',
            onComplete: () => text.destroy()
        });

        return text;
    },

    // Building scale pulse
    buildingPulse: (scene, building, scale = 1.3, duration = 200) => {
        scene.tweens.add({
            targets: building,
            scaleX: scale,
            scaleY: scale,
            duration: duration,
            yoyo: true,
            ease: 'Back.out'
        });
    },

    // Merge path visualization (drag line)
    mergePath: (scene, fromX, fromY, toX, toY) => {
        const graphics = scene.add.graphics();
        graphics.lineStyle(4, 0xffd700, 0.8);
        graphics.beginPath();
        graphics.moveTo(fromX, fromY);
        graphics.lineTo(toX, toY);
        graphics.strokePath();

        // Animate dash
        const dashGraphics = scene.add.graphics();
        dashGraphics.lineStyle(4, 0xffd700, 1);

        let progress = 0;
        const animate = () => {
            progress += 0.05;
            if (progress > 1) progress = 0;

            dashGraphics.clear();
            dashGraphics.lineStyle(4, 0xffd700, 1);
            dashGraphics.beginPath();
            const startX = fromX + (toX - fromX) * progress;
            const startY = fromY + (toY - fromY) * progress;
            const endX = fromX + (toX - fromX) * Math.min(1, progress + 0.3);
            const endY = fromY + (toY - fromY) * Math.min(1, progress + 0.3);
            dashGraphics.moveTo(startX, startY);
            dashGraphics.lineTo(endX, endY);
            dashGraphics.strokePath();

            if (progress < 1) {
                scene.time.delayedCall(50, animate);
            } else {
                graphics.destroy();
                dashGraphics.destroy();
            }
        };
        animate();
    },

    // Success flash on target building
    successFlash: (scene, building, color = 0x38b25d) => {
        scene.tweens.add({
            targets: building,
            tint: color,
            duration: 100,
            yoyo: true,
            repeat: 2,
            onComplete: () => building.clearTint()
        });
    }
};

/**
 * Create a particle texture for merge effects
 */
export function createParticleTexture(scene) {
    const graphics = scene.make.graphics({ x: 0, y: 0, add: false });
    graphics.fillStyle(0xffffff);
    graphics.fillCircle(4, 4, 4);
    graphics.generateTexture('particle', 8, 8);
    graphics.destroy();
}

/**
 * Merge sound effects (placeholder - would use Web Audio API)
 */
export const MERGE_SOUNDS = {
    merge: 'merge.wav',
    levelUp: 'levelup.wav',
    error: 'error.wav',
    place: 'place.wav'
};

/**
 * Play merge sound (stub for Web Audio integration)
 */
export function playMergeSound(type = 'merge') {
    // In production: use AudioContext to play generated or loaded sounds
    console.log(`[Sound] Playing: ${MERGE_SOUNDS[type]}`);
}