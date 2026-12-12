# 0006: three.js in the package, no JavaScript build

Status: Accepted

## Context

The view is drawn with three.js
([0005](0005-low-poly-3d-view-with-three-js.md)). Students install the
simulator with pip, and may use it in a classroom with slow or no
internet. three.js is published as JavaScript modules on npm, and
browsers can load such modules directly.

## Decision

A release of three.js's module build, with the add-ons the view uses
and its licence, is copied into the Python package beside the view's
own files. The view is plain JavaScript modules, which the browser
loads with an import map: no npm, bundler or TypeScript.

## Alternatives rejected

- Loading three.js from a CDN: nothing to copy, but the view breaks
  without internet, and depends on a third party while students use it.
- npm with a bundler: managed versions and a smaller download, but a
  second package manager, and a build step before each test run and
  release, for a view of a few files.

## Consequences

- The package carries the copied three.js files.
- Upgrading three.js means replacing them, and the version they came
  from is recorded beside them.
- The view's files have to be in the built package, so tests run
  against a built wheel too.

## Revisit if

- The view grows past what plain modules keep manageable, such as many
  files or types shared with the Python side.
- three.js needs upgrading often.
