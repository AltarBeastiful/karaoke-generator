// PROTOTYPE. Each returns {node, set(semitones), info()}: one shifter on the mix of the two tracks.
import SignalsmithStretch from './lib/signalsmith/SignalsmithStretch.mjs';
import {SoundTouchNode} from './lib/soundtouch/SoundTouchNode.js';

export const engines = {
  async signalsmith(ctx) {
    const node = await SignalsmithStretch(ctx, {numberOfInputs: 1, numberOfOutputs: 1, outputChannelCount: [2]});
    const latency = await node.latency();
    return {node, set: semitones => node.schedule({active: true, semitones}), info: () => `delay ${Math.round(latency * 1000)} ms`};
  },
  async soundtouch(ctx) {
    if (!ctx.stRegistered) await (ctx.stRegistered = SoundTouchNode.register(ctx, new URL('./lib/soundtouch/soundtouch-processor.js', import.meta.url).href));
    const node = new SoundTouchNode({context: ctx});
    return {node, set: k => { node.pitchSemitones.value = k; }, info: () => `underruns ${node.metrics?.underrunCount ?? '–'}`};
  },
};
