// Stage complete outputs next to their destinations, then replace each file atomically.
import { accessSync, constants, chmodSync, lstatSync, mkdtempSync, realpathSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import { basename, dirname, join } from 'node:path';

export function writeOutputs(output) {
  const staged = [], destinations = new Set();
  try {
    for (let [path, bytes] of output) {
      path = join(realpathSync(dirname(path)), basename(path));
      let old = lstatSync(path, { throwIfNoEntry: false });
      if (old?.isSymbolicLink()) { path = realpathSync(path); old = lstatSync(path); }
      if (old && !old.isFile()) throw new Error('Not a regular output file: ' + path);
      if (old) accessSync(path, constants.W_OK);
      const key = process.platform === 'win32' ? path.toLowerCase() : path;
      if (destinations.has(key)) throw new Error('Repeated output: ' + path);
      destinations.add(key);
      const dir = mkdtempSync(join(dirname(path), '.sculptis-')), file = join(dir, 'output');
      staged.push({ dir, file, path });
      writeFileSync(file, bytes);
      if (old) chmodSync(file, old.mode & 0o777);
    }
    for (const { file, path } of staged) renameSync(file, path);
  } finally {
    for (const { dir } of staged) rmSync(dir, { recursive: true, force: true });
  }
}
