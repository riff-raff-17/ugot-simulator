// Driving the robot from the keyboard, in drive mode (ADR-0047): the
// button over the 3D view, the bar along its bottom, and the keys.
//
// The simulator says whether drive mode is on, in the `drive-mode`
// event, and stops the robot unless it's steered again within
// view_server.py's `STEER_HOLD_S`. So a page that closes, or loses the
// simulator, needn't say so.

// What each key adds to what's steered, by its place on the keyboard
// (`KeyboardEvent.code`), so they're together whatever the layout.
const DRIVE_KEYS = {
  KeyW: { forward: 1 },
  KeyS: { forward: -1 },
  KeyA: { right: -1 },
  KeyD: { right: 1 },
  KeyQ: { leftTurn: 1 },
  KeyE: { leftTurn: -1 },
};
// The same, for a robot with an arm. Space steers nothing: it opens or
// closes the clamp as it's pressed.
const ARM_KEYS = {
  KeyI: { armUp: 1 },
  KeyK: { armUp: -1 },
  KeyJ: { armLeft: 1 },
  KeyL: { armLeft: -1 },
  Space: {},
};

// How often the page steers again while keys are held: several times in
// `STEER_HOLD_S`, so one late request doesn't stop the robot.
const STEER_EVERY_MS = 150;

// How fast the robot turns, for each cm/s the slider is set to. At its
// most, the turn is within mecanum.py's `FASTEST_TURN_DEG_S`.
const TURN_DEG_S_PER_CM_S = 3;

// How fast the arm turns left or right, as a share of how fast its slider
// has it raised: slower, as the jaws are further from what it turns on.
const ARM_TURN_SHARE = 0.75;

// Has `control` lose the focus once used with the mouse: the browser
// outlines a control with the focus at the next key, which here drives
// the robot. Reached with the keyboard, it keeps its outline.
export function dropMouseFocus(control) {
  control.addEventListener('pointerdown', () => {
    window.addEventListener('pointerup', () => control.blur(), { once: true });
  });
}

export class Driving {
  // `canSteer` returns whether the page shows the arena, rather than its
  // editor or the garage, whose keys and fields are their own.
  constructor(canSteer) {
    this.on = false;
    this._canSteer = canSteer;
    // Whether this page may drive, as the `arena` event says.
    this._allowed = false;
    this._keys = DRIVE_KEYS;
    this._held = new Set();
    this._steering = false;
    this._steerAgain = false;
    this._timer = null;
    this._elements = Object.fromEntries(
      ['drive', 'drive-bar', 'drive-controls', 'drive-watching', 'drive-speed',
        'drive-speed-shown', 'arm-controls', 'arm-speed', 'arm-speed-shown', 'drive-stop', 'drive-status']
        .map((id) => [id, document.getElementById(id)]),
    );
    const e = this._elements;
    e.drive.addEventListener('click', () => this._ask(!this.on));
    e['drive-stop'].addEventListener('click', () => this._ask(false));
    for (const speed of [e['drive-speed'], e['arm-speed']]) {
      speed.addEventListener('input', () => {
        this._showSpeeds();
        if (this._held.size) this._steer();
      });
      dropMouseFocus(speed);
    }
    dropMouseFocus(e.drive);
    window.addEventListener('keydown', (event) => this._onKeyDown(event));
    window.addEventListener('keyup', (event) => {
      if (!this._held.delete(event.code)) return;
      // Else Space presses the button with the focus, such as Stop driving.
      event.preventDefault();
      this._heldChanged();
    });
    // The page isn't told of keys released while it's not in front.
    window.addEventListener('blur', () => this._release());
    this._showSpeeds();
  }

  // Takes whether drive mode is on, from the `drive-mode` event.
  set(on) {
    this.on = on;
    if (!on) this._release();
    this.show();
  }

  setAllowed(allowed) {
    this._allowed = allowed;
    this.show();
  }

  // Takes whether the robot has an arm, whose keys work only then.
  setArm(hasArm) {
    this._keys = hasArm ? { ...DRIVE_KEYS, ...ARM_KEYS } : DRIVE_KEYS;
    this._elements['arm-controls'].hidden = !hasArm;
    const gone = [...this._held].filter((code) => !(code in this._keys));
    if (!gone.length) return;
    for (const code of gone) this._held.delete(code);
    this._heldChanged();
  }

  // Turns drive mode off, as the page leaves the arena for its editor or
  // the garage, where nothing would show it's on.
  leave() {
    this._release();
    if (this.on && this._allowed) this._ask(false);
  }

  // Shows the button and the bar where they apply now.
  show() {
    const e = this._elements;
    const shown = this._canSteer();
    e.drive.hidden = !shown || !this._allowed;
    e.drive.setAttribute('aria-pressed', String(this.on));
    e['drive-bar'].hidden = !shown || !this.on;
    e['drive-controls'].hidden = !this._allowed;
    e['drive-watching'].hidden = this._allowed;
    if (!this.on) e['drive-status'].hidden = true;
    this._showHeld();
  }

  async _ask(on) {
    try {
      await this._post('drive-mode', { on });
    } catch {
      // The panel says when the simulator can't be reached.
    }
  }

  _onKeyDown(event) {
    if (!this.on || !this._allowed || !this._canSteer()) return;
    // A shortcut, such as Ctrl+W, is the browser's. On a Mac, keys
    // released while Cmd is held aren't told.
    if (event.ctrlKey || event.metaKey || event.altKey) {
      this._release();
      return;
    }
    if (!(event.code in this._keys)) return;
    // Else a list with the focus, such as Model, chooses by the letter,
    // and Space scrolls the panel.
    event.preventDefault();
    if (event.repeat || this._held.has(event.code)) return;
    this._held.add(event.code);
    this._heldChanged();
    if (event.code === 'Space') this._switchClamp();
  }

  async _switchClamp() {
    try {
      await this._post('clamp', {});
    } catch {
      // `_steer`, asked as the key went down, says when the simulator
      // can't be reached.
    }
  }

  _release() {
    if (!this._held.size) return;
    this._held.clear();
    this._heldChanged();
  }

  _heldChanged() {
    this._showHeld();
    this._steer();
  }

  // What the held keys ask for, no faster on a diagonal.
  _steered() {
    const sum = { forward: 0, right: 0, leftTurn: 0, armUp: 0, armLeft: 0 };
    for (const code of this._held) {
      for (const [way, by] of Object.entries(this._keys[code])) sum[way] += by;
    }
    const speed = this._elements['drive-speed'].valueAsNumber;
    const armSpeed = this._elements['arm-speed'].valueAsNumber;
    const share = speed / (Math.hypot(sum.forward, sum.right) || 1);
    return {
      right_cm_s: sum.right * share,
      forward_cm_s: sum.forward * share,
      left_turn_deg_s: sum.leftTurn * speed * TURN_DEG_S_PER_CM_S,
      arm_up_deg_s: sum.armUp * armSpeed,
      arm_left_deg_s: sum.armLeft * armSpeed * ARM_TURN_SHARE,
    };
  }

  // Sends what's steered now, and again while keys are held. One request at a
  // time, so that an older one can't arrive after a stop.
  async _steer() {
    if (this._steering) {
      this._steerAgain = true;
      return;
    }
    clearTimeout(this._timer);
    this._steering = true;
    let reached = true;
    do {
      this._steerAgain = false;
      try {
        await this._post('steer', this._steered());
        reached = true;
      } catch {
        reached = false;
      }
    } while (this._steerAgain);
    this._steering = false;
    this._elements['drive-status'].hidden = reached;
    if (this._held.size) this._timer = setTimeout(() => this._steer(), STEER_EVERY_MS);
  }

  async _post(path, body) {
    const response = await fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (!response.ok) throw new Error(response.statusText);
  }

  _showSpeeds() {
    const e = this._elements;
    e['drive-speed-shown'].textContent = `${e['drive-speed'].value} cm/s`;
    e['arm-speed-shown'].textContent = `${e['arm-speed'].value}°/s`;
  }

  _showHeld() {
    for (const key of this._elements['drive-controls'].querySelectorAll('[data-key]')) {
      key.classList.toggle('held', this._held.has(key.dataset.key));
    }
  }
}
