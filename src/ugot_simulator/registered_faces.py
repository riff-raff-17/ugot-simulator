"""The faces registered under names, and what registering one needs to
know: the camera's last pictures, and the pictures the SDK uploads
(ADR-0029).
"""

from __future__ import annotations

import hashlib
import threading
from collections import OrderedDict

from ugot_simulator.arena import Arena, Pose

# How many of the camera's last pictures, and of the last pictures
# uploaded, are kept. `face_recognition_add_name` uploads the picture
# it read just before; more are kept for a program that reads pictures
# meanwhile, as on another thread.
PICTURES_KEPT = 10
UPLOADS_KEPT = 10


class RegisteredFaces:
    """The names registered for drawn people (`arena.PEOPLE`), which last
    until the simulator stops, and the pictures a face is registered
    from. Each picture is known by its bytes' digest, and kept as the
    arena and robot's pose it was drawn from. Any thread may call it.
    """

    def __init__(self) -> None:
        # Each name and its person, in the order they were registered.
        self._names: dict[str, str] = {}
        # The camera's last pictures, and the digest of each picture
        # uploaded, by its file name; oldest first.
        self._pictures: OrderedDict[bytes, tuple[Arena, Pose]] = OrderedDict()
        self._uploads: OrderedDict[str, bytes] = OrderedDict()
        self._lock = threading.Lock()

    def sent(self, jpeg: bytes, arena: Arena, pose: Pose) -> None:
        """Keeps the picture `jpeg`, drawn of `arena` from a robot at
        `pose`, as one of the last `PICTURES_KEPT`.
        """
        self._keep(self._pictures, _digest(jpeg), (arena, pose), PICTURES_KEPT)

    def uploaded(self, file_name: str, picture: bytes) -> None:
        """Keeps `picture`, uploaded as `file_name`, as one of the last
        `UPLOADS_KEPT`, in place of any uploaded before under that name.
        """
        self._keep(self._uploads, file_name, _digest(picture), UPLOADS_KEPT)

    def was_uploaded(self, file_name: str) -> bool:
        """Returns whether a picture uploaded as `file_name` is one of
        the last `UPLOADS_KEPT`.
        """
        with self._lock:
            return file_name in self._uploads

    def drawn_from(self, file_name: str) -> tuple[Arena, Pose] | None:
        """Returns the arena and pose the picture uploaded as `file_name`
        was drawn from, or `None` if no picture is kept under that name,
        or it isn't one of the camera's that are kept.
        """
        with self._lock:
            digest = self._uploads.get(file_name)
            return None if digest is None else self._pictures.get(digest)

    def register(self, name: str, person: str) -> None:
        """Registers `person` under `name`, which leaves any person it
        was registered for.
        """
        with self._lock:
            self._names.pop(name, None)
            self._names[name] = person

    def delete(self, name: str) -> None:
        """Deletes `name`, if it's registered."""
        with self._lock:
            self._names.pop(name, None)

    def names(self) -> list[str]:
        """Returns the names, in the order they were registered."""
        with self._lock:
            return list(self._names)

    def name_of(self, person: str) -> str:
        """Returns the name `person` was last registered under, or `""`
        if none.
        """
        with self._lock:
            return next(
                (
                    name
                    for name, named in reversed(self._names.items())
                    if named == person
                ),
                "",
            )

    def _keep(self, kept: OrderedDict, key, value, most: int) -> None:
        """Puts `value` at `key` in `kept`, as its newest, and drops its
        oldest past `most`.
        """
        with self._lock:
            kept.pop(key, None)
            kept[key] = value
            while len(kept) > most:
                kept.popitem(last=False)


def _digest(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()
