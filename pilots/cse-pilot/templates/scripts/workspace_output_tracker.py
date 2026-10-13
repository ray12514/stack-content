#!/usr/bin/env python3
"""Record action-owned Python/Spack writes, never discover them by walking trees."""
import builtins
import contextlib
import fcntl
import io
import json
import multiprocessing.process
import os
import pathlib
from pathlib import Path
import runpy
import shutil
import stat
import sys


ROOT_NAMES = ('CSE_BUILD_WORKSPACE', 'CSE_SHARED_SOURCE_CACHE_ROOT',
              'CSE_SHARED_MISC_CACHE_ROOT', 'CSE_VIEWS_ROOT', 'CSE_MODULES_ROOT',
              'CSE_BUILDCACHE_ROOT')
EXCLUDED_NAMES = ('CSE_INSTALL_TREE_ROOT', 'SPACK_USER_STATE_ROOT', 'CSE_BUILD_STAGE')
ACTIVE_TRACKING = []


def run_tracked_worker(target, arguments, keywords):
    """Pickleable target for fork, spawn and forkserver Spack build workers."""
    # Forked workers inherit the parent's Python hooks but not shared memory.
    # Restore those copied hooks before recording the worker's own outputs.
    while ACTIVE_TRACKING and ACTIVE_TRACKING[-1][0] != os.getpid():
        _, patches = ACTIVE_TRACKING.pop()
        for owner, name, original in reversed(patches):
            setattr(owner, name, original)
    with tracking(os.environ.get('CSE_OUTPUT_RECEIPT')):
        return target(*arguments, **keywords)


def inside(path, root):
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def path_name(value, directory_fd=None):
    if isinstance(value, int):
        return None
    try:
        path = os.fsdecode(value)
    except TypeError:
        return None
    if not os.path.isabs(path) and directory_fd is not None:
        # Spack's supported writes use full paths; Linux dir_fd writes are also
        # resolved without following the final entry (which may be a symlink).
        path = os.path.join(os.readlink('/proc/self/fd/' + str(directory_fd)), path)
    path = os.path.abspath(path)
    return os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path))


class Outputs:
    def __init__(self, environment):
        self.roots = tuple(os.path.realpath(environment[name]) for name in ROOT_NAMES
                           if environment.get(name))
        self.excluded = tuple(os.path.realpath(environment[name]) for name in EXCLUDED_NAMES
                              if environment.get(name))
        self.lexical_excluded = tuple(os.path.abspath(environment[name]) for name in EXCLUDED_NAMES
                                      if environment.get(name))
        self.entries = set()
        self.trees = set()

    def protected(self, path):
        return any(inside(path, root) for root in self.excluded)

    def record(self, value, directory_fd=None):
        if not isinstance(value, int) and directory_fd is None:
            lexical = os.path.abspath(os.fsdecode(value))
            if any(inside(lexical, root) for root in self.lexical_excluded + self.excluded):
                return
        path = path_name(value, directory_fd)
        if path and not self.protected(path):
            self.entries.add(path)

    def moved(self, source, destination, directory):
        # Atomic file replacement maps just that file. Directory moves also
        # move action-generated files staged outside the shared roots.
        if directory:
            self.entries = {destination + p[len(source):] if inside(p, source) else p
                            for p in self.entries}
            self.trees = {destination + p[len(source):] if inside(p, source) else p
                          for p in self.trees}
            if not self.protected(destination):
                self.trees.add(destination)
        elif source in self.entries:
            self.entries.remove(source)
        self.record(destination)
        self.record(os.path.dirname(source))

    def document(self):
        entries, trees = set(), set()
        for path in self.entries | self.trees:
            roots = [root for root in self.roots if inside(path, root)]
            if not roots or self.protected(path):
                continue
            root = max(roots, key=len)
            if path in self.trees:
                # A moved package/view subtree is this action's output. Never
                # turn an action receipt into a scan of a declared shared root.
                if path == root:
                    raise ValueError('refusing a recursive shared-root receipt: ' + path)
                trees.add(path)
            while inside(path, root):
                entries.add(path)
                if path == root:
                    break
                path = os.path.dirname(path)
        return {'entries': sorted(entries), 'trees': sorted(trees)}

    def append(self, receipt):
        document = self.document()
        if not document['entries'] and not document['trees']:
            return
        with open(receipt, 'a') as stream:
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
            stream.write(json.dumps(document, sort_keys=True) + '\n')
            stream.flush()
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


@contextlib.contextmanager
def tracking(receipt):
    if not receipt:
        yield
        return
    outputs = Outputs(os.environ)
    originals = []
    replacements = {}
    frame = (os.getpid(), originals)
    ACTIVE_TRACKING.append(frame)

    def patch(owner, name, replacement):
        original = getattr(owner, name)
        originals.append((owner, name, original))
        wrapped = replacement(original)
        replacements[id(original)] = wrapped
        setattr(owner, name, wrapped)

    def opening(original):
        def call(file, mode='r', *args, **kwargs):
            result = original(file, mode, *args, **kwargs)
            if any(flag in mode for flag in 'wax+'):
                outputs.record(file)
            return result
        return call

    def os_open(original):
        def call(path, flags, *args, **kwargs):
            result = original(path, flags, *args, **kwargs)
            if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
                outputs.record(path, kwargs.get('dir_fd'))
            return result
        return call

    def mutation(original):
        def call(path, *args, **kwargs):
            result = original(path, *args, **kwargs)
            outputs.record(path, kwargs.get('dir_fd'))
            return result
        return call

    def removal(original):
        def call(path, *args, **kwargs):
            named = path_name(path, kwargs.get('dir_fd'))
            result = original(path, *args, **kwargs)
            if named:
                outputs.record(os.path.dirname(named))
            return result
        return call

    def move(original):
        def call(source, destination, *args, **kwargs):
            source_path = path_name(source, kwargs.get('src_dir_fd'))
            destination_path = path_name(destination, kwargs.get('dst_dir_fd'))
            directory = stat.S_ISDIR(os.lstat(source_path).st_mode)
            result = original(source, destination, *args, **kwargs)
            outputs.moved(source_path, destination_path, directory)
            return result
        return call

    def link(original):
        def call(source, destination, *args, **kwargs):
            result = original(source, destination, *args, **kwargs)
            source_path = path_name(source, kwargs.get('src_dir_fd'))
            destination_path = path_name(destination, kwargs.get('dst_dir_fd'))
            # A view hardlink must not chmod its protected installed inode.
            if outputs.protected(source_path):
                outputs.record(os.path.dirname(destination_path))
            else:
                outputs.record(destination_path)
            return result
        return call

    def symlink(original):
        def call(source, destination, *args, **kwargs):
            result = original(source, destination, *args, **kwargs)
            outputs.record(destination, kwargs.get('dir_fd'))
            return result
        return call

    def start_process(original):
        def call(process, *args, **kwargs):
            if process._target is not None and process._target is not run_tracked_worker:
                target, arguments, keywords = process._target, process._args, process._kwargs
                process._target = run_tracked_worker
                process._args = (target, arguments, keywords)
                process._kwargs = {}
                try:
                    return original(process, *args, **kwargs)
                finally:
                    # BaseProcess.start removes these references on success.
                    if hasattr(process, '_target'):
                        process._target, process._args, process._kwargs = target, arguments, keywords
            return original(process, *args, **kwargs)
        return call

    try:
        patch(builtins, 'open', opening)
        patch(io, 'open', opening)
        patch(os, 'open', os_open)
        for name in ('mkdir', 'chmod', 'chown', 'utime'):
            patch(os, name, mutation)
        for name in ('unlink', 'remove', 'rmdir'):
            patch(os, name, removal)
        for name in ('rename', 'replace'):
            patch(os, name, move)
        patch(os, 'link', link)
        patch(os, 'symlink', symlink)
        patch(multiprocessing.process.BaseProcess, 'start', start_process)
        # Spack FileCache imports llnl.filesystem.rename before this bootstrap.
        # Follow those already-imported aliases as well as os.* calls; otherwise
        # atomic cache commits would name only their now-deleted temp files.
        for module in tuple(sys.modules.values()):
            namespace = getattr(module, '__dict__', {})
            for name, value in tuple(namespace.items()):
                wrapped = replacements.get(id(value))
                if wrapped is not None:
                    originals.append((module, name, value))
                    setattr(module, name, wrapped)
        accessor = getattr(pathlib, '_normal_accessor', None)  # Python 3.6–3.9
        if accessor is not None:
            for name in ('open', 'mkdir', 'chmod', 'unlink', 'rmdir', 'rename', 'replace'):
                value = getattr(accessor, name, None)
                wrapped = replacements.get(id(value))
                if wrapped is not None:
                    originals.append((accessor, name, value))
                    setattr(accessor, name, wrapped)
        yield
    finally:
        for owner, name, original in reversed(originals):
            setattr(owner, name, original)
        if ACTIVE_TRACKING and ACTIVE_TRACKING[-1] is frame:
            ACTIVE_TRACKING.pop()
        outputs.append(receipt)


def copy_presentation(arguments):
    source, destination, temporary = map(Path, arguments)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if temporary.exists() or temporary.is_symlink():
        raise ValueError('stale presentation staging path: ' + str(temporary))
    try:
        shutil.copy2(str(source), str(temporary))
        os.replace(str(temporary), str(destination))
    finally:
        if temporary.exists():
            temporary.unlink()


def record_paths(paths):
    """An action can name accepted live edits it did not itself write (reconcile)."""
    receipt = os.environ.get('CSE_OUTPUT_RECEIPT')
    if receipt:
        outputs = Outputs(os.environ)
        for path in paths:
            outputs.record(path)
        outputs.append(receipt)


def main(argv=None):
    arguments = list(sys.argv[1:] if argv is None else argv)
    receipt = os.environ.get('CSE_OUTPUT_RECEIPT')
    with tracking(receipt):
        if arguments[:1] == ['copy-presentation']:
            copy_presentation(arguments[1:])
            return 0
        if arguments[:1] == ['python'] and len(arguments) > 1 and arguments[1] not in ('-c', '-m'):
            sys.argv = arguments[1:]
            runpy.run_path(arguments[1], run_name='__main__')
            return 0
        import spack.main
        return spack.main.main(arguments)


if __name__ == '__main__':
    # Keep worker targets importable when Spack runs this module as __main__.
    # A nested runpy script temporarily replaces __main__ during tracked work.
    from workspace_output_tracker import main as dispatch
    sys.exit(dispatch())
