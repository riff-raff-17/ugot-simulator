# Blockly

Copied unchanged from the npm package
[blockly 13.5.1](https://registry.npmjs.org/blockly/-/blockly-13.5.1.tgz),
as
[decision 0050](../../../../docs/decisions/0050-block-programs-are-made-into-python-by-the-simulator.md)
says:

| Here                    | In the npm package        |
|-------------------------|---------------------------|
| `blockly_compressed.js` | `blockly_compressed.js`   |
| `msg/en.js`             | `msg/en.js`               |
| `media/`                | `media/*.svg` and `*.cur` |
| `LICENSE`               | `LICENSE`                 |

To upgrade, replace these files with the same ones from the new
release, update the version above, and check the blocks page by hand.
