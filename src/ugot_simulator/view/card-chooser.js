// The arena editor's chooser of what a card shows: every picture it can
// have, over the 3D view; and the pictures' URLs. Which cards have one,
// and what's in it, is the editor's: it knows nothing of the draft.

// More pictures in a set than this go `MANY_COLUMNS` to a row, rather
// than `FEW_COLUMNS`.
const FEW = 8;
const FEW_COLUMNS = 4;
const MANY_COLUMNS = 5;

// Returns the URL of the picture on `card`, as an arena file gives one,
// with `defaults`, the `arena` event's `editing.defaults`, for what it
// leaves out: view_server.py's `/card-picture`.
export function cardPictureUrl(card, defaults) {
  const query = new URLSearchParams();
  if ('face' in card) {
    query.set('face', card.face);
    query.set('emotion', card.emotion ?? defaults.emotion);
    query.set('mask', card.mask ?? defaults.mask);
  } else if ('text' in card) {
    for (const line of card.text) query.append('text', line);
  } else {
    for (const key of ['tag_id', 'hand', 'body']) {
      if (key in card) query.set(key, card[key]);
    }
  }
  return `card-picture?${query}`;
}

// Has `image`, an `<img>`, show the picture at `url`, asking for it again
// if it failed to load.
export function setPicture(image, url) {
  const failed = image.complete && !image.naturalWidth;
  if (image.getAttribute('src') !== url || failed) image.src = url;
}

// The chooser, in `element`, closed until `open`.
export class CardChooser {
  constructor(element) {
    this._element = element;
    // Its pictures while it's open: each one's button, image, key and
    // value, and its key's value when a card leaves it out.
    this._tiles = [];
    this._onClose = null;
  }

  get isOpen() {
    return !this._element.hidden;
  }

  // Opens it, titled `title`, with a set of pictures for each of `menus`,
  // `{ label, key, options, fallback }`: an option, `[value, text]`, is
  // pictured as `card` with `value` at `key`. `choose` takes the key and
  // value of one clicked, and `onClose` is called as it closes, with
  // whether it had the focus. Requires it closed.
  open({ title, menus, card, defaults, choose, onClose }) {
    this._defaults = defaults;
    this._onClose = onClose;
    const heading = document.createElement('b');
    heading.textContent = title;
    const close = document.createElement('button');
    close.type = 'button';
    close.textContent = 'Close';
    close.addEventListener('click', () => this.close());
    const header = document.createElement('header');
    header.append(heading, close);
    this._element.setAttribute('aria-label', title);
    this._element.replaceChildren(header);
    for (const { label, key, options, fallback } of menus) {
      if (menus.length > 1) {
        const name = document.createElement('h2');
        name.textContent = label;
        this._element.append(name);
      }
      const set = document.createElement('div');
      set.className = 'tiles';
      set.setAttribute('role', 'group');
      set.setAttribute('aria-label', label);
      set.style.setProperty('--columns', options.length > FEW ? MANY_COLUMNS : FEW_COLUMNS);
      for (const [value, text] of options) {
        const image = document.createElement('img');
        image.alt = '';
        const name = document.createElement('span');
        name.textContent = text;
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'tile';
        button.append(image, name);
        button.addEventListener('click', () => {
          if (button.getAttribute('aria-pressed') !== 'true') choose(key, value);
        });
        set.append(button);
        this._tiles.push({ button, image, key, value, fallback });
      }
      this._element.append(set);
    }
    this.update(card);
    this._element.hidden = false;
    this._element.querySelector('[aria-pressed="true"]')?.focus();
  }

  // Shows the pictures for `card` as it is now, with those it has
  // pressed, if it's open. Requires `card` to show the same kind of
  // picture as `open`'s.
  update(card) {
    for (const { button, image, key, value, fallback } of this._tiles) {
      setPicture(image, cardPictureUrl({ ...card, [key]: value }, this._defaults));
      button.setAttribute('aria-pressed', String((card[key] ?? fallback) === value));
    }
  }

  // Closes it, if it's open.
  close() {
    if (!this.isOpen) return;
    const focused = this._element.contains(document.activeElement);
    this._element.hidden = true;
    this._element.replaceChildren();
    this._tiles = [];
    this._onClose(focused);
  }
}
