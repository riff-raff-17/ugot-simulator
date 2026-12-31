// The blocks page (ADR-0050): the blocks, Run and Stop, and the Python
// the simulator makes from them.
//
// The page sends the simulator the blocks, as block_programs.py's
// `python_for` takes them, never code. The simulator says how the program
// is getting on in the `program` event of `/blocks/state`, a stream that
// also tells it the page is still open.

const { Blockly } = window;

// uCode's colours for the same categories.
const CONTROL = '#ffaa00';
const OPERATORS = '#69cf71';
const VARIABLES = '#ff8f26';
const FUNCTIONS = '#ff7a6e';
const MOTION = '#d560ed';
const SENSOR = '#7779fb';
const TOOLS = '#b4b0c2';
const START = '#7779fb';

const FORWARD_OR_BACKWARD = [['Forward', 'forward'], ['Backward', 'backward']];
const LEFT_OR_RIGHT = [['Turn left in place', 'left'], ['Turn right in place', 'right']];
const SECONDS_OR_CM = [['second', 's'], ['cm', 'cm']];
const SECONDS_OR_DEGREES = [['second', 's'], ['degrees', 'deg']];
const SUMS = [['+', 'add'], ['-', 'subtract'], ['×', 'multiply'], ['÷', 'divide'],
  ['%', 'remainder'], ['^', 'power']];
const COMPARISONS = [['>', 'more'], ['≥', 'at_least'], ['<', 'less'], ['≤', 'at_most'],
  ['=', 'same'], ['≠', 'different']];
const WORKINGS = ['abs', 'round', 'floor', 'ceiling', 'sq', 'sqrt'].map((name) => [name, name]);
const SENSORS = [['21', '21']];

const KEEPS_GOING = 'Keeps going until another driving block, or the end of the program. '
  + 'Put a wait after it.';
const WHICH_WAY = '0 is forward, 90 right, -90 left and 180 backward.';

const choice = (name, options) => ({ type: 'field_dropdown', name, options });
// A gap for a number, which has `value` typed in it until a block covers
// it. The limits are those of block_programs.py's `BLOCKS`.
const number = (name, value, min, max, precision = 1) => (
  { type: 'input_value', name, check: 'Number', typed: { value, min, max, precision } });
const anyNumber = (name, value) => number(name, value, -1e9, 1e9, 0);
const count = (name, value) => number(name, value, -1e6, 1e6);
const truth = (name) => ({ type: 'input_value', name, check: 'Boolean' });
const inside = (name) => ({ type: 'input_statement', name });
const LINE = { type: 'input_dummy' };
// Functions' names are kept as Blockly's variables, of a type of their
// own, so they're renamed and deleted alike.
const VARIABLE = { type: 'field_variable', name: 'name', variableTypes: [''], defaultType: '' };
const FUNCTION = {
  type: 'field_variable', name: 'name', variableTypes: ['function'], defaultType: 'function',
};
const speedCm = number('speed', 40, 5, 80);
const speedDeg = number('speed', 40, 5, 280);
const amount = number('amount', 2, 1, 360);
const angle = number('angle', 90, -180, 180);

// Each block's words, as uCode has them where it has the block, with %1
// for the first of its parts, and so on. One with `gives` goes in a gap;
// the rest go in a script, and nothing can follow one that's `last`.
const BLOCKS = {
  wait: { colour: CONTROL, words: 'wait %1 second', args: [number('seconds', 1, 0, 3600, 0)] },
  repeat: {
    colour: CONTROL,
    words: 'repeat %1 %2 %3',
    args: [number('times', 3, 0, 10000), LINE, inside('body')],
  },
  forever: { colour: CONTROL, words: 'forever %1 %2', args: [LINE, inside('body')], last: true },
  count: {
    colour: CONTROL,
    words: 'use %1 from %2 to %3 step %4 %5 %6',
    args: [{ ...VARIABLE, variable: 'i' }, count('first', 1), count('last', 10),
      { type: 'field_number', name: 'step', value: 1, min: -1e6, max: 1e6, precision: 1 },
      LINE, inside('body')],
    tooltip: 'Goes round once for each number, which the variable holds. '
      + 'A step below 0 counts down.',
  },
  if: {
    colour: CONTROL,
    words: 'if %1 then %2 %3',
    args: [truth('test'), LINE, inside('body')],
  },
  if_else: {
    colour: CONTROL,
    words: 'if %1 then %2 %3 else %4 %5',
    args: [truth('test'), LINE, inside('body'), LINE, inside('else')],
  },
  wait_until: { colour: CONTROL, words: 'wait until %1', args: [truth('test')] },
  repeat_until: {
    colour: CONTROL,
    words: 'repeat until %1 %2 %3',
    args: [truth('test'), LINE, inside('body')],
  },
  break_loop: { colour: CONTROL, words: 'break loop', args: [], last: true },

  sum: {
    colour: OPERATORS,
    words: '%1 %2 %3',
    args: [anyNumber('a', 1), choice('sum', SUMS), anyNumber('b', 1)],
    gives: 'Number',
    tooltip: '% is what’s left over from dividing, and ^ is to the power of.',
  },
  random: {
    colour: OPERATORS,
    words: 'pick random %1 to %2',
    args: [count('a', 1), count('b', 100)],
    gives: 'Number',
  },
  compare: {
    colour: OPERATORS,
    words: '%1 %2 %3',
    args: [anyNumber('a', 50), choice('sign', COMPARISONS), anyNumber('b', 50)],
    gives: 'Boolean',
  },
  both_or_either: {
    colour: OPERATORS,
    words: '%1 %2 %3',
    args: [truth('a'), choice('which', [['And', 'and'], ['Or', 'or']]), truth('b')],
    gives: 'Boolean',
  },
  not: { colour: OPERATORS, words: 'not %1', args: [truth('a')], gives: 'Boolean' },
  working: {
    colour: OPERATORS,
    words: '%1 ( %2 )',
    args: [choice('working', WORKINGS), anyNumber('a', 0)],
    gives: 'Number',
    tooltip: 'abs drops a minus sign, floor rounds down, ceiling rounds up, '
      + 'sq is a number times itself, and sqrt is its square root.',
  },
  most_or_least: {
    colour: OPERATORS,
    words: '%1 ( %2 , %3 )',
    args: [choice('which', [['max', 'max'], ['min', 'min']]), anyNumber('a', 1),
      anyNumber('b', 2)],
    gives: 'Number',
  },

  variable: { colour: VARIABLES, words: '%1', args: [VARIABLE], gives: 'Number' },
  set: { colour: VARIABLES, words: 'set %1 to %2', args: [VARIABLE, anyNumber('value', 0)] },
  change: {
    colour: VARIABLES,
    words: 'change %1 by %2',
    args: [VARIABLE, anyNumber('value', 1)],
  },
  call: { colour: FUNCTIONS, words: '%1', args: [FUNCTION] },

  drive_for: {
    colour: MOTION,
    words: 'Mecanum Wheel Car %1 speed %2 cm/s, duration %3 %4',
    args: [choice('direction', FORWARD_OR_BACKWARD), speedCm, amount,
      choice('unit', SECONDS_OR_CM)],
  },
  turn_for: {
    colour: MOTION,
    words: 'Mecanum Wheel Car %1 speed %2 °/s, continuous %3 %4',
    args: [choice('turn', LEFT_OR_RIGHT), speedDeg, amount, choice('unit', SECONDS_OR_DEGREES)],
  },
  shift_for: {
    colour: MOTION,
    words: 'Mecanum Wheel Car is translated %1 degrees, with a speed of %2 cm/s, %3 %4',
    args: [angle, speedCm, amount, choice('unit', SECONDS_OR_CM)],
    tooltip: `Drives that way without turning. ${WHICH_WAY}`,
  },
  drive: {
    colour: MOTION,
    words: 'Mecanum Wheel Car %1 speed %2 cm/s',
    args: [choice('direction', FORWARD_OR_BACKWARD), speedCm],
    tooltip: KEEPS_GOING,
  },
  turn: {
    colour: MOTION,
    words: 'Mecanum Wheel Car %1 speed %2 °/s',
    args: [choice('turn', LEFT_OR_RIGHT), speedDeg],
    tooltip: KEEPS_GOING,
  },
  shift: {
    colour: MOTION,
    words: 'Mecanum Wheel Car is translated %1 degrees, with a speed of %2 cm/s',
    args: [angle, speedCm],
    tooltip: `Drives that way without turning. ${WHICH_WAY} ${KEEPS_GOING}`,
  },
  stop: { colour: MOTION, words: 'Mecanum Wheel Car stop', args: [] },

  distance_is: {
    colour: SENSOR,
    words: 'TOF Module ID- %1 distance to obstacle %2 %3 cm',
    args: [choice('sensor', SENSORS), choice('sign', COMPARISONS), anyNumber('cm', 8)],
    gives: 'Boolean',
  },
  distance: {
    colour: SENSOR,
    words: 'TOF Module ID - %1 measures its distance to the obstacle (cm)',
    args: [choice('sensor', SENSORS)],
    gives: 'Number',
    tooltip: '250 with nothing in range.',
  },

  exit: { colour: TOOLS, words: 'Exit program', args: [], last: true },
};

const elements = Object.fromEntries(
  ['blocks', 'run', 'stop', 'status', 'python', 'values', 'naming', 'naming-title', 'name', 'cancel',
    'project', 'new', 'open', 'save', 'save-as', 'opening', 'none', 'projects', 'leaving'].map((id) => [id, document.getElementById(id)]),
);

let workspace = null;
// The program's state, from the last `program` event, or `null` while the
// simulator can't be reached.
let state = null;
// What's wrong with the blocks, or with the last request.
let problem = null;
// The program whose Python is shown or asked for, as JSON.
let asked = null;
let asking = false;

// Where unsaved blocks are kept, in `localStorage`, for a page that's
// reloaded or closed.
const DRAFT_KEY = 'ugot-simulator-blocks';
// The project's file, or `null` before it's saved, and what it held when
// it was opened or saved, for the simulator to check it's unchanged.
let file = null;
let base = null;
// The blocks as opened or last saved, as JSON.
let saved = '';
// What `keep` last kept.
let kept = null;
// The blocks on a page that's just been opened, or after New.
let blank = null;

// The type of the block that's typed in for a gap with these limits.
const typedIn = ({ min, max, precision }) => `number ${min} ${max} ${precision}`;

function defineBlocks() {
  const gaps = Object.values(BLOCKS).flatMap(({ args }) => args).filter(({ typed }) => typed);
  const numbers = new Map(gaps.map(({ typed }) => [typedIn(typed), typed]));
  Blockly.common.defineBlocksWithJsonArray([
    {
      type: 'start',
      message0: 'When the Run button is clicked',
      nextStatement: null,
      colour: START,
      hat: 'cap',
    },
    { type: 'define', message0: 'define %1', args0: [FUNCTION], nextStatement: null,
      colour: FUNCTIONS, hat: 'cap' },
    ...[...numbers].map(([type, { min, max, precision }]) => ({
      type,
      message0: '%1',
      args0: [{ type: 'field_number', name: 'number', min, max, precision }],
      output: 'Number',
      colour: OPERATORS,
    })),
    ...Object.entries(BLOCKS).map(([type, { colour, words, args, last, gives, tooltip }]) => ({
      type,
      message0: words,
      args0: args,
      inputsInline: true,
      ...(gives ? { output: gives } : { previousStatement: null }),
      ...(gives || last ? {} : { nextStatement: null }),
      colour,
      tooltip: tooltip ?? '',
    })),
  ]);
}

// Returns a new block for the list, with its numbers typed in, and named
// after `variable` if it's given.
function fresh(type, variable) {
  const inputs = {};
  for (const { name, typed } of BLOCKS[type]?.args ?? []) {
    if (typed) {
      inputs[name] = { shadow: { type: typedIn(typed), fields: { number: typed.value } } };
    }
  }
  const fields = variable && {
    name: { id: variable.getId(), name: variable.getName(), type: variable.getType() },
  };
  return { kind: 'block', type, inputs, ...(fields && { fields }) };
}

function category(name, colour) {
  return {
    kind: 'category',
    name,
    colour,
    contents: Object.entries(BLOCKS)
      .filter(([, block]) => block.colour === colour)
      .map(([type]) => fresh(type)),
  };
}

const named = (type) => workspace.getVariableMap().getVariablesOfType(type);

function variablesList() {
  const variables = named('');
  const button = { kind: 'button', text: 'Make a Variable', callbackkey: 'variable' };
  if (!variables.length) return [button];
  const newest = variables.at(-1);
  return [button, ...variables.map((each) => fresh('variable', each)),
    fresh('set', newest), fresh('change', newest)];
}

function functionsList() {
  const defined = new Set(
    workspace.getBlocksByType('define').map((block) => block.getFieldValue('name')),
  );
  return [
    { kind: 'button', text: 'Create a new function', callbackkey: 'function' },
    ...named('function').flatMap((each) => [
      // One whose own block was deleted can have it back.
      ...(defined.has(each.getId()) ? [] : [fresh('define', each)]),
      fresh('call', each),
    ]),
  ];
}

// Asks for a name, in the page: some browsers don't have `prompt`. Calls
// `then` with it, or `null` if it's cancelled.
function askName(title, value, then) {
  const { naming, name } = elements;
  elements['naming-title'].textContent = title;
  name.value = value;
  naming.returnValue = '';
  naming.addEventListener('close', () => {
    then(naming.returnValue === 'ok' ? name.value.trim() || null : null);
  }, { once: true });
  naming.showModal();
  name.select();
}

// Makes a variable or a function, and calls `then` with it.
function make(type, title, then) {
  askName(title, '', (name) => {
    if (!name) return;
    const same = named(type).find((each) => each.getName().toLowerCase() === name.toLowerCase());
    if (!same) then(workspace.getVariableMap().createVariable(name, type));
    workspace.refreshToolboxSelection();
  });
}

// Puts a new function's own block below the others.
function define(variable) {
  const { bottom } = workspace.getBlocksBoundingBox();
  const { type, fields } = fresh('define', variable);
  Blockly.serialization.blocks.append({ type, fields, x: 40, y: bottom + 40 }, workspace);
}

// Returns what's in `block`, as the simulator takes it.
function parts(block) {
  const made = { type: block.type, fields: {}, values: {} };
  for (const field of block.getFields()) {
    // Its words are fields too, without names.
    if (!field.name) continue;
    const variable = field instanceof Blockly.FieldVariable;
    made.fields[field.name] = variable ? field.getText() : field.getValue();
  }
  for (const { name, type } of block.inputList) {
    const inner = block.getInputTargetBlock(name);
    if (type === Blockly.inputs.inputTypes.STATEMENT) made[name] = script(inner);
    else if (inner) made.values[name] = value(inner);
  }
  return made;
}

const value = (block) => block.getFieldValue('number') ?? parts(block);

// Returns `block` and those after it, as the simulator takes them.
function script(block) {
  const blocks = [];
  for (let next = block; next; next = next.getNextBlock()) {
    blocks.push({ id: next.id, ...parts(next) });
  }
  return blocks;
}

function wholeProgram() {
  const [start] = workspace.getBlocksByType('start');
  return {
    script: script(start.getNextBlock()),
    functions: workspace.getBlocksByType('define').map((block) => (
      { name: block.getField('name').getText(), body: script(block.getNextBlock()) })),
  };
}

// Returns the simulator's answer: with an `error` when it refuses, or
// can't be reached.
async function ask(path, options) {
  try {
    return await (await fetch(path, options)).json();
  } catch {
    return { error: "Can't reach the simulator. Is it running?" };
  }
}

function send(method, path, body) {
  return ask(path, {
    method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
}

const post = (path, body) => send('POST', path, body);

const blocksNow = () => Blockly.serialization.workspaces.save(workspace);

// Shows the project's name and whether it's saved, and keeps the blocks
// in this browser.
function keep() {
  const blocks = blocksNow();
  const changed = JSON.stringify(blocks) !== saved;
  elements.project.textContent = `${file ?? 'New project'}${changed ? ' (not saved)' : ''}`;
  elements.save.disabled = !changed && file !== null;
  const draft = JSON.stringify({ blocks, file, base, saved });
  // Only what's new, so a page left open doesn't replace another's blocks
  // as it closes.
  if (draft === kept) return;
  kept = draft;
  try {
    localStorage.setItem(DRAFT_KEY, draft);
  } catch {
    // A browser that keeps nothing: the blocks last until it's closed.
  }
}

const unsaved = () => JSON.stringify(blocksNow()) !== saved;

// Puts `blocks`, as Blockly saved them, on the page in place of its own,
// or leaves those there and returns false if they can't be read.
function show(blocks) {
  const before = blocksNow();
  try {
    Blockly.serialization.workspaces.load(blocks, workspace);
    const starts = workspace.getBlocksByType('start');
    if (starts.length !== 1) throw new Error('not one start block');
    starts[0].setDeletable(false);
  } catch {
    Blockly.serialization.workspaces.load(before, workspace);
    return false;
  }
  workspace.clearUndo();
  return true;
}

// Has the blocks on the page be those of `name`, which holds `value`.
function belongTo(name, value) {
  file = name;
  base = value;
  saved = JSON.stringify(blocksNow());
  keep();
}

function complain(error) {
  problem = error ?? null;
  showState();
}

// Shows a dialog, and returns the value of the button that closed it: ''
// for Cancel, or Escape.
function choose(dialog) {
  return new Promise((resolve) => {
    dialog.returnValue = '';
    dialog.addEventListener('close', () => resolve(dialog.returnValue), { once: true });
    dialog.showModal();
  });
}

const mayLeave = async () => !unsaved() || await choose(elements.leaving) === 'leave';

async function startNew() {
  if (!await mayLeave()) return;
  show(blank);
  belongTo(null, null);
}

async function open() {
  if (!await mayLeave()) return;
  const { files, folder, error } = await ask('blocks/projects');
  complain(error);
  if (error) return;
  elements.none.textContent = files.length ? '' : `There are no projects in ${folder} yet.`;
  elements.projects.replaceChildren(...files.map((name) => {
    const button = document.createElement('button');
    button.value = name;
    button.textContent = name;
    return button;
  }));
  const chosen = await choose(elements.opening);
  if (!chosen) return;
  const answer = await post('blocks/open', { file: chosen });
  if (answer.error) complain(answer.error);
  else if (show(answer.value.workspace)) belongTo(answer.name, answer.value);
  else complain(`${chosen} has blocks this simulator doesn't know.`);
}

// Saves to the project's file, or to a new one called `name`.
async function saveTo(name) {
  const workspaceNow = blocksNow();
  const value = { version: 1, workspace: workspaceNow };
  const answer = await send('PUT', 'blocks/project', { value, file, base, name });
  complain(answer.error);
  if (answer.error) return;
  file = answer.name;
  base = value;
  // What changed during the save is still unsaved.
  saved = JSON.stringify(workspaceNow);
  keep();
}

function saveAs() {
  askName('Save the project as', file?.replace(/\.blocks$/, '') ?? '', (name) => {
    if (name) saveTo(name);
  });
}

function save() {
  if (file === null) saveAs();
  else if (unsaved()) saveTo();
}

// Brings back the blocks this browser kept, if it kept any.
function bringBack() {
  let draft = null;
  try {
    draft = JSON.parse(localStorage.getItem(DRAFT_KEY));
  } catch {
    // None that can be read.
  }
  if (draft?.blocks && show(draft.blocks)) ({ file, base, saved } = draft);
  keep();
}

// Asks for the Python once the blocks have changed: one request at a
// time, the newest blocks next.
async function showPython() {
  if (asking) return;
  asking = true;
  for (;;) {
    const program = wholeProgram();
    const json = JSON.stringify(program);
    if (json === asked) break;
    asked = json;
    const { python, error } = await post('blocks/python', program);
    elements.python.textContent = python ?? '';
    problem = error ?? null;
    showState();
  }
  asking = false;
}

const WORDS = {
  idle: 'Ready.',
  running: 'Running…',
  finished: 'Finished.',
  stopped: 'Stopped.',
};

function showState() {
  const running = state?.state === 'running';
  elements.run.disabled = !state || running;
  elements.stop.disabled = !running;
  const wrong = state ? problem ?? state.error : "Can't reach the simulator. Is it running?";
  elements.status.textContent = wrong ?? WORDS[state.state];
  elements.status.classList.toggle('wrong', Boolean(wrong));
}

// Shows what the distance sensor reads, and what the program's variables
// hold, or held as it ended.
function showValues({ distance_cm: distance, variables }) {
  const rows = [
    ['Distance to obstacle', distance === null ? 'No sensor' : `${distance.toFixed(1)} cm`],
    ...Object.entries(variables),
  ];
  elements.values.replaceChildren(...rows.flatMap(([name, held]) => {
    const [term, value] = [document.createElement('dt'), document.createElement('dd')];
    term.textContent = name;
    value.textContent = held;
    return [term, value];
  }));
}

async function run() {
  // Until the simulator says it's running, so a second click doesn't
  // start it again.
  elements.run.disabled = true;
  const { error } = await post('blocks/run', wholeProgram());
  problem = error ?? null;
  if (error) showState();
}

async function stop() {
  const { error } = await post('blocks/stop', {});
  problem = error ?? null;
  if (error) showState();
}

function listen() {
  const stream = new EventSource('blocks/state');
  stream.addEventListener('program', (event) => {
    const reconnected = state === null;
    state = JSON.parse(event.data);
    showState();
    if (!reconnected) return;
    // What was asked for may have been lost with the simulator.
    asked = null;
    showPython();
  });
  stream.addEventListener('values', (event) => showValues(JSON.parse(event.data)));
  // Lights up the block that's running, if it's still on this page.
  stream.addEventListener('block', (event) => {
    workspace.highlightBlock(JSON.parse(event.data).id);
  });
  stream.addEventListener('error', () => {
    state = null;
    workspace.highlightBlock(null);
    elements.values.replaceChildren();
    showState();
  });
}

function main() {
  // Functions are renamed and deleted with these too.
  Object.assign(Blockly.Msg, {
    RENAME_VARIABLE: 'Rename…',
    RENAME_VARIABLE_TITLE: 'New name for “%1”',
    DELETE_VARIABLE: 'Delete “%1”',
    DELETE_VARIABLE_CONFIRMATION: 'Delete “%2” and the %1 blocks that use it?',
  });
  Blockly.dialog.setPrompt(askName);
  elements.cancel.addEventListener('click', () => elements.naming.close());
  defineBlocks();
  workspace = Blockly.inject(elements.blocks, {
    renderer: 'zelos',
    media: './blockly/media/',
    sounds: false,
    trashcan: true,
    grid: { spacing: 24, length: 2, colour: '#dde3ea', snap: false },
    zoom: { controls: true, wheel: false, startScale: 0.75 },
    move: { scrollbars: true, drag: true, wheel: true },
    toolbox: {
      kind: 'categoryToolbox',
      // In uCode's order.
      contents: [
        category('Control', CONTROL),
        category('Operators', OPERATORS),
        { kind: 'category', name: 'Variables', colour: VARIABLES, custom: 'variables' },
        { kind: 'category', name: 'Functions', colour: FUNCTIONS, custom: 'functions' },
        category('Motion', MOTION),
        category('Sensor', SENSOR),
        category('Tools', TOOLS),
      ],
    },
  });
  workspace.registerToolboxCategoryCallback('variables', variablesList);
  workspace.registerToolboxCategoryCallback('functions', functionsList);
  workspace.registerButtonCallback('variable', () => make('', 'New Variable', () => {}));
  workspace.registerButtonCallback('function', () => make('function', 'New function', define));

  const start = workspace.newBlock('start');
  start.setDeletable(false);
  start.initSvg();
  start.render();
  start.moveBy(40, 40);
  blank = blocksNow();
  saved = JSON.stringify(blank);
  bringBack();

  // Greys out blocks that aren't under the start block, which don't run.
  workspace.addChangeListener(Blockly.Events.disableOrphans);
  workspace.addChangeListener((event) => {
    if (event.isUiEvent || workspace.isDragging()) return;
    keep();
    showPython();
  });
  // Blockly tells of a change a moment after it, which can be too late.
  window.addEventListener('pagehide', keep);
  elements.new.addEventListener('click', startNew);
  elements.open.addEventListener('click', open);
  elements.save.addEventListener('click', save);
  elements['save-as'].addEventListener('click', saveAs);
  document.addEventListener('keydown', (event) => {
    if (!(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== 's') return;
    event.preventDefault();
    if (!document.querySelector('dialog[open]')) save();
  });
  elements.run.addEventListener('click', run);
  elements.stop.addEventListener('click', stop);
  listen();
}

main();
