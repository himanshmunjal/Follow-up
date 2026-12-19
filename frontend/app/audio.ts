// Browser estimates only. No audio samples leave these analysers.
export function measure(send: (kind: string, ms: number) => void) {
  const context = new AudioContext();
  let mic: AnalyserNode | undefined, remote: AnalyserNode | undefined;
  function attach(track: MediaStreamTrack, local: boolean) {
    const node = context.createAnalyser();
    node.fftSize = 1024;
    context.createMediaStreamSource(new MediaStream([track])).connect(node);
    if (local) mic = node;
    else remote = node;
  }
  const samples = new Float32Array(1024);
  function audible(node?: AnalyserNode) {
    if (!node) return false;
    node.getFloatTimeDomainData(samples);
    let energy = 0;
    for (const x of samples) energy += x * x;
    return energy / samples.length > 0.00015;
  }
  let lastMic = 0,
    started = 0,
    lastRemote = 0,
    overlap = 0,
    waiting = 0;
  const timer = setInterval(() => {
    if (!mic || !remote || document.hidden) return;
    const now = performance.now();
    if (audible(mic)) {
      if (now - lastMic > 180 || !started) {
        started = now;
        if (lastRemote && now - lastRemote < 80) overlap = now;
      }
      lastMic = now;
      if (now - started > 180) waiting = now;
    }
    if (audible(remote)) {
      if (waiting && now - waiting > 180 && now - lastRemote > 180) {
        send("reply", now - waiting);
        waiting = 0;
      }
      lastRemote = now;
    } else if (overlap && now - lastRemote > 120) {
      if (lastMic - overlap > 120)
        send("interrupt", Math.max(0, lastRemote - overlap));
      overlap = 0;
    }
  }, 20);
  return {
    attach,
    close() {
      clearInterval(timer);
      context.close();
    },
  };
}
