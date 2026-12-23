// What the page's parts share (main.js made them; the reasons are in docs/architecture.md): G, one object that everybody reads
// and changes, and the few things that never change.
import * as THREE from 'three';
import { boot } from './bridge.js';

export const G = {
  S: boot.settings,
  rect: { x: 0, y: 0, width: 0, height: 0 },        // her input box, logical px

  // --- avatar + sizes ---
  av: null, anim: null,
  // Life settings in effect: [life] as set, scaled down on battery (power_mode auto) or in saver mode.
  power: { ac: true, full: true }, LIFE: null,
  H: 0, PPM: 0, CW: 0, CH: 0,                      // her height px, px per metre, canvas size
  canvasAt: null,                                     // [x, y] of the canvas's top-left, logical px

  world: { w: innerWidth, h: innerHeight, top: 0, platforms: [] },
  body: null, brain: null,

  // --- state for the frame policy ---
  paused: false, hidden: false, screencast: false,
  lastActivity: performance.now(),        // last time anything moved / changed
  hovering: false,
  mouseAt: null,                          // [x, y] of the last pointer event over her
  cursor: null,                           // {x, y, t: when it last moved}, from the host (Hyprland)
  headAt: null,                           // her head on screen last frame [x, y]
  hipsAt: null,                           // her hips on screen last frame [x, y]
  cardAt: null,                            // where the day's surprise lies { x, y, width, height } (parts/days.js)
  chat: null,                              // the chat box (chat.js), made at the end of this file
  wearing: boot.settings.avatar.model,                 // the model she has on (as settings.toml names it)
  musicOn: false,                          // an allowed app plays music (the host tells us)
  musicTier: 'none',                       // what she hears ([dance] listen): beat (dance), calm (sway), none
  musicBpm: 0,                             // its tempo, when her ear found a steady one
  musicSince: 0,                           // when the music started (her ear decides in ~5 s; she nods meanwhile)
  focusing: false,                         // a focus session's work time (round 3.7): she reacts as in Focus, sits on your window
  ringing: null,                           // an alarm, a timer or a break call rings: { what, since, timer }
  // --- tests (testhooks.js) ---
  slow: 1, trace: null, strip: null, armBench: null, film: null,
  // Made by main.js, in this order: sched (scheduler.js), animDefs, springRules, talk, follow, gait, body, brain, act, ledge, panel, react,
  // upper, hands, feelings, chat. Set at the top of the file they belong to: press, sparkAt, prevX (touch), hairOf, softTurn, flyFast (pose),
  // rescaled, drawn, pictureWanted, portraitOf (stage), back (wear), cutLog, faceKey (stats).
};

export const ROOT = new URL('../../', location.href);          // repo root (index.html is app/web/index.html)
export const canvas = document.getElementById('c');
export const hud = document.getElementById('hud');
export const bubble = document.getElementById('bubble');
export const pokes = [];                            // times of recent pokes (poked again and again: annoyed)
export const _gv = new THREE.Vector3();
