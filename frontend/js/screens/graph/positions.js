// Saves moved nodes: waits for a pause, then sends all of them in one request. Only one
// request runs at a time, so an older place never overwrites a newer one.
//
//   const saver = createPositionSaver({ send, onState });
//   saver.add([{ id, x, y }]);
//   onState('waiting' | 'saving' | 'saved' | 'failed', error)

const PAUSE = 600;

export function createPositionSaver({ send, onState }) {
  const unsaved = new Map();
  let timer;
  let running = null;

  async function sendAll() {
    while (unsaved.size) {
      const batch = [...unsaved.values()];
      onState('saving');
      try {
        await send(batch);
      } catch (error) {
        onState('failed', error);
        return false;
      }
      // A node that moved again meanwhile stays for the next round.
      for (const position of batch) {
        if (unsaved.get(position.id) === position) unsaved.delete(position.id);
      }
    }
    onState('saved');
    return true;
  }

  // Resolves with true once everything is saved.
  async function flush() {
    clearTimeout(timer);
    running ??= sendAll().finally(() => { running = null; });
    return running;
  }

  return {
    unsaved,
    flush,
    add(positions) {
      for (const position of positions) unsaved.set(position.id, position);
      onState('waiting');
      clearTimeout(timer);
      timer = setTimeout(flush, PAUSE);
    },
    stop() {
      clearTimeout(timer);
      unsaved.clear();
    },
    // Forget nodes that somebody else has deleted: one of them fails the whole request.
    keepOnly(nodesById) {
      for (const id of unsaved.keys()) if (!nodesById.has(id)) unsaved.delete(id);
    },
  };
}
