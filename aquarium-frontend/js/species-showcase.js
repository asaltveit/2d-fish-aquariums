/**
 * species-showcase.js — standalone 2D animated fish showcase.
 *
 * Shows Atlantic Salmon, Goldfish, and Ocellaris Clownfish with:
 *   • Species-accurate render specs (size, coloration, locomotion, fins)
 *   • Inter-species interactions: salmon chases smaller fish, clownfish
 *     defend territory against goldfish, goldfish graze peacefully.
 *
 * No backend required — runs entirely in the browser.
 */

import { FishRenderer } from './fish-renderer.js';
import { FishAnimator }  from './fish-animator.js';

// ── Species render specifications ─────────────────────────────────────────────
// Values derived from FishBase morphology + locomotion research:
//   Salmo salar (Salmonidae → subcarangiform, max ~150 cm, silver-spotted)
//   Carassius auratus (Cyprinidae → subcarangiform, max ~45 cm, golden, deep-bodied)
//   Amphiprion ocellaris (Pomacentridae → subcarangiform, max ~11 cm, orange/white banded)

const SALMON_SPEC = {
  body_length_px:       130,
  body_depth_ratio:     0.20,    // highly streamlined fusiform body
  locomotion_type:      'subcarangiform',
  body_undulation:      0.55,
  tail_shape:           'forked',
  pectoral_fin_role:    'steering',
  stroke_period_frames: 22,      // brisk, powerful stroke
  max_tail_angle_deg:   30,
  hover_mode:           false,
  dorsal_color:         '#6a8892',  // blue-grey back
  ventral_color:        '#c8dce0',  // silver-white belly
  fin_colors: {
    caudal:   '#7a9098',
    dorsal:   '#5a7880',
    anal:     '#a8c0c8',
    pectoral: '#b8ccd0',
    pelvic:   '#b0c8cc',
  },
  lateral_line_color:  '#b8d0d8',
  iridescent:          true,
  pattern:             'spotted',
  pattern_color:       '#1e2830',   // dark parr/smolt spots
  dorsal_fin_rays:     14,
  anal_fin_rays:       11,
  has_finlets:         false,
  available_actions:   ['idle_swim','turn_left','turn_right','dive','surface','startle','attack_strike','feeding_bite'],
  feeding_style:       'ram-strike',
  mouth_gape:          'medium',
};

const GOLDFISH_SPEC = {
  body_length_px:       72,
  body_depth_ratio:     0.54,    // deep round body (common goldfish)
  locomotion_type:      'subcarangiform',
  body_undulation:      0.55,
  tail_shape:           'forked',
  pectoral_fin_role:    'steering',
  stroke_period_frames: 32,      // leisurely, slow swimmer
  max_tail_angle_deg:   38,
  hover_mode:           false,
  dorsal_color:         '#c88010',  // rich golden-orange
  ventral_color:        '#e0a820',  // bright gold belly
  fin_colors: {
    caudal:   '#d49010',
    dorsal:   '#d49010',
    anal:     '#d49010',
    pectoral: '#e0b828',
    pelvic:   '#e0b828',
  },
  lateral_line_color:  null,
  iridescent:          true,      // goldfish have a metallic sheen
  pattern:             'none',
  pattern_color:       null,
  dorsal_fin_rays:     18,
  anal_fin_rays:       6,
  has_finlets:         false,
  available_actions:   ['idle_swim','turn_left','turn_right','feeding_bite','suction_feed','startle'],
  feeding_style:       'suction',
  mouth_gape:          'small',
};

const CLOWNFISH_SPEC = {
  body_length_px:       52,
  body_depth_ratio:     0.62,    // stocky oval body — clownfish are very deep-bodied
  locomotion_type:      'subcarangiform',
  body_undulation:      0.60,    // slightly high — gives their characteristic waddle
  tail_shape:           'rounded',
  pectoral_fin_role:    'steering',
  stroke_period_frames: 28,
  max_tail_angle_deg:   40,
  hover_mode:           false,
  dorsal_color:         '#d44a0a',  // orange-red
  ventral_color:        '#e06818',  // slightly lighter orange
  fin_colors: {
    caudal:   '#e06818',
    dorsal:   '#0e0e18',   // black dorsal fin (species characteristic)
    anal:     '#0e0e18',   // black anal fin
    pectoral: '#e06818',
    pelvic:   '#0e0e18',
  },
  lateral_line_color:  null,
  iridescent:          false,
  pattern:             'banded_vertical',
  pattern_color:       '#f8f4ec',   // white bands bordered by black (see _drawVBands)
  dorsal_fin_rays:     11,
  anal_fin_rays:       13,
  has_finlets:         false,
  available_actions:   ['idle_swim','turn_left','turn_right','startle','threat_display','suction_feed'],
  feeding_style:       'suction',
  mouth_gape:          'small',
};

// ── Species zone centers (as fraction of canvas height) ───────────────────────
const ZONES = {
  salmon:    0.28,   // active mid-upper swimmer
  goldfish:  0.67,   // bottom grazer
  clownfish: 0.50,   // mid-water near "anemone"
};

// ── Showcase class ─────────────────────────────────────────────────────────────

export class SpeciesShowcase {
  constructor(canvas) {
    this._canvas  = canvas;
    this._ctx     = canvas.getContext('2d');
    this._fish    = [];           // { renderer, animator, speciesKey, spec }
    this._bubbles = [];
    this._lastTime            = null;
    this._interactionCooldown = 0;
    this._behaviorTimer       = 0;
    this._spawnBubbles(22);
  }

  init() {
    this._resize();
    const cw = this._canvas.width;
    const ch = this._canvas.height;

    // Atlantic Salmon — 1 fish, upper-mid zone
    this._addFish(SALMON_SPEC,    'salmon',    cw * 0.50, ch * ZONES.salmon);

    // Goldfish — 2 fish, lower-mid zone
    this._addFish(GOLDFISH_SPEC,  'goldfish',  cw * 0.26, ch * ZONES.goldfish);
    this._addFish(GOLDFISH_SPEC,  'goldfish',  cw * 0.74, ch * (ZONES.goldfish + 0.05));

    // Clownfish — 3 fish clustered together (mimics staying near an anemone)
    this._addFish(CLOWNFISH_SPEC, 'clownfish', cw * 0.43, ch * ZONES.clownfish);
    this._addFish(CLOWNFISH_SPEC, 'clownfish', cw * 0.57, ch * (ZONES.clownfish - 0.05));
    this._addFish(CLOWNFISH_SPEC, 'clownfish', cw * 0.50, ch * (ZONES.clownfish + 0.06));

    requestAnimationFrame(t => this._loop(t));
  }

  // ── Private: setup ──────────────────────────────────────────────────────────

  _addFish(spec, speciesKey, x, y) {
    const cw = this._canvas.width, ch = this._canvas.height;
    const id  = speciesKey + '_' + (Math.random() * 1e6 | 0);
    this._fish.push({
      renderer:   new FishRenderer(spec),
      animator:   new FishAnimator(id, spec, x, y, cw, ch),
      speciesKey,
      spec,
    });
  }

  _spawnBubbles(n) {
    for (let i = 0; i < n; i++) this._bubbles.push({
      x: Math.random(), y: 0.9 + Math.random() * 0.1,
      r: 0.003 + Math.random() * 0.004,
      speed: 0.003 + Math.random() * 0.006,
      wobble: Math.random() * Math.PI * 2,
    });
  }

  // ── Private: loop ───────────────────────────────────────────────────────────

  _loop(timestamp) {
    const dt = this._lastTime ? Math.min(timestamp - this._lastTime, 100) : 16;
    this._lastTime = timestamp;
    this._resize();
    this._update(dt);
    this._draw(dt);
    requestAnimationFrame(t => this._loop(t));
  }

  _resize() {
    const canvas = this._canvas;
    const w = canvas.parentElement?.clientWidth || canvas.clientWidth || 800;
    const h = Math.round(w * 0.625);
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w; canvas.height = h; canvas.style.height = h + 'px';
      this._fish.forEach(({animator}) => { animator.canvasW = w; animator.canvasH = h; });
    }
  }

  // ── Private: update + interactions ─────────────────────────────────────────

  _update(dt) {
    this._fish.forEach(({animator}) => animator.update(dt));

    this._interactionCooldown -= dt;
    if (this._interactionCooldown <= 0) {
      this._interactionCooldown = 2500 + Math.random() * 3000;
      this._checkInteractions();
    }

    this._behaviorTimer -= dt;
    if (this._behaviorTimer <= 0) {
      this._behaviorTimer = 5000 + Math.random() * 6000;
      this._triggerRandomBehaviors();
    }
  }

  _checkInteractions() {
    const cw = this._canvas.width, ch = this._canvas.height;

    // Salmon chases the nearest small fish when it gets within range.
    const salmon = this._fish.find(f => f.speciesKey === 'salmon');
    if (salmon) {
      const chaseR = salmon.spec.body_length_px * 2.5;
      let closest = null, closestDist = Infinity;
      for (const fish of this._fish) {
        if (fish === salmon) continue;
        const dx = salmon.animator.x - fish.animator.x;
        const dy = salmon.animator.y - fish.animator.y;
        const d  = Math.sqrt(dx * dx + dy * dy);
        if (d < chaseR && d < closestDist) { closest = fish; closestDist = d; }
      }
      if (closest) {
        salmon.animator.triggerAction('attack_strike', 1400, {
          x: closest.animator.x / cw,
          y: closest.animator.y / ch,
        });
        closest.animator.triggerAction('startle', 900);
      }
    }

    // Clownfish are territorial: threat-display when goldfish enter their zone.
    const clownfish = this._fish.filter(f => f.speciesKey === 'clownfish');
    const goldfish   = this._fish.filter(f => f.speciesKey === 'goldfish');
    for (const cf of clownfish) {
      for (const gf of goldfish) {
        const dx = cf.animator.x - gf.animator.x;
        const dy = cf.animator.y - gf.animator.y;
        if (Math.sqrt(dx * dx + dy * dy) < cf.spec.body_length_px * 3.5) {
          cf.animator.triggerAction('threat_display', 2000);
          break;
        }
      }
    }
  }

  _triggerRandomBehaviors() {
    for (const fish of this._fish) {
      const r = Math.random();
      if      (fish.speciesKey === 'goldfish'  && r < 0.45) fish.animator.triggerAction('feeding_bite', 2500);
      else if (fish.speciesKey === 'clownfish' && r < 0.30) fish.animator.triggerAction('threat_display', 1800);
      else if (fish.speciesKey === 'salmon'    && r < 0.12) fish.animator.triggerAction('startle', 700);
    }
  }

  // ── Private: draw ──────────────────────────────────────────────────────────

  _draw(dt) {
    const ctx = this._ctx, cw = this._canvas.width, ch = this._canvas.height;

    // Deep tropical-ocean background
    const bg = ctx.createLinearGradient(0, 0, 0, ch);
    bg.addColorStop(0,   '#16506e');
    bg.addColorStop(0.4, '#0c2840');
    bg.addColorStop(1,   '#060e1c');
    ctx.fillStyle = bg; ctx.fillRect(0, 0, cw, ch);

    this._drawLightShaft(ctx, cw, ch);
    this._drawAnemone(ctx, cw, ch);
    this._drawBubbles(ctx, cw, ch, dt);

    this._fish.forEach(({renderer, animator}) => renderer.draw(ctx, animator.animState));
  }

  _drawLightShaft(ctx, cw, ch) {
    const t  = Date.now() / 6000;
    const cx = cw * (0.5 + Math.sin(t) * 0.18);
    const lg = ctx.createLinearGradient(cx, 0, cx + ch * 0.15, ch * 0.6);
    lg.addColorStop(0,   'rgba(180,230,255,0.08)');
    lg.addColorStop(0.7, 'rgba(180,230,255,0.02)');
    lg.addColorStop(1,   'rgba(0,0,0,0)');
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(cx - cw * 0.04, 0); ctx.lineTo(cx + cw * 0.04, 0);
    ctx.lineTo(cx + cw * 0.18, ch * 0.65); ctx.lineTo(cx - cw * 0.12, ch * 0.65);
    ctx.closePath(); ctx.fillStyle = lg; ctx.fill();
    ctx.restore();
  }

  // Stylised sea-anemone cluster — visual anchor for the clownfish territory.
  _drawAnemone(ctx, cw, ch) {
    const cx = cw * 0.50, cy = ch * 0.58;
    const t  = Date.now() / 2000;
    ctx.save();
    for (let i = 0; i < 14; i++) {
      const angle  = (i / 14) * Math.PI * 2 + Math.sin(t + i * 0.7) * 0.12;
      const len    = ch * (0.07 + Math.sin(t * 0.8 + i) * 0.015);
      const thick  = cw * 0.007 * (1 - Math.abs(Math.sin(i * 0.9)) * 0.4);
      const endX   = cx + Math.cos(angle) * len;
      const endY   = cy + Math.sin(angle) * len * 0.55;
      const grad   = ctx.createLinearGradient(cx, cy, endX, endY);
      grad.addColorStop(0, 'rgba(200,80,140,0.70)');
      grad.addColorStop(1, 'rgba(255,140,200,0.30)');
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.quadraticCurveTo(
        cx + Math.cos(angle + 0.4) * len * 0.55,
        cy + Math.sin(angle + 0.4) * len * 0.35,
        endX, endY,
      );
      ctx.strokeStyle = grad;
      ctx.lineWidth = thick;
      ctx.lineCap = 'round';
      ctx.stroke();
      // Tip bulb
      ctx.beginPath(); ctx.arc(endX, endY, thick * 1.2, 0, Math.PI * 2);
      ctx.fillStyle = 'rgba(255,160,210,0.60)'; ctx.fill();
    }
    // Base disk
    const baseGrad = ctx.createRadialGradient(cx, cy, 0, cx, cy, cw * 0.03);
    baseGrad.addColorStop(0, 'rgba(160,60,100,0.80)');
    baseGrad.addColorStop(1, 'rgba(80,30,50,0.10)');
    ctx.beginPath(); ctx.arc(cx, cy, cw * 0.025, 0, Math.PI * 2);
    ctx.fillStyle = baseGrad; ctx.fill();
    ctx.restore();
  }

  _drawBubbles(ctx, cw, ch, dt) {
    ctx.save();
    for (const b of this._bubbles) {
      b.y     -= b.speed * (dt / 1000);
      b.wobble += (dt / 1000) * 1.5;
      if (b.y < -0.02) { b.y = 1.02; b.x = Math.random(); }
      const px = (b.x + Math.sin(b.wobble) * 0.008) * cw;
      const py = b.y * ch;
      const pr = b.r * Math.min(cw, ch);
      ctx.beginPath(); ctx.arc(px, py, pr, 0, Math.PI * 2);
      ctx.strokeStyle = 'rgba(180,220,255,0.28)'; ctx.lineWidth = 0.5; ctx.stroke();
    }
    ctx.restore();
  }
}
