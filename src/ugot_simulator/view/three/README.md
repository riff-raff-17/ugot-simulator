# three.js

Copied unchanged from the npm package
[three 0.187.0](https://registry.npmjs.org/three/-/three-0.187.0.tgz)
(release r187), as
[decision 0006](../../../../docs/decisions/0006-three-js-in-the-package-no-js-build.md)
says:

| Here                               | In the npm package                       |
|------------------------------------|------------------------------------------|
| `three.module.js`                  | `build/three.module.js`                  |
| `three.core.js`                    | `build/three.core.js`                    |
| `addons/controls/OrbitControls.js` | `examples/jsm/controls/OrbitControls.js` |
| `LICENSE`                          | `LICENSE`                                |

To upgrade, replace these files with the same ones from the new
release, update the version above, and check the view by hand.
