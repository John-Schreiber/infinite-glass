// Minimal SoundFont 2.01 (SF2) RIFF parser.
// Reads presets, instruments, zones, generators, sample headers, and 16-bit PCM.

"use strict";

const readAscii = (view, offset, length) => {
  let out = "";
  for (let i = 0; i < length; i++) {
    const c = view.getUint8(offset + i);
    if (c === 0) break;
    out += String.fromCharCode(c);
  }
  return out;
};

const timecentsToSeconds = (tc) => Math.max(0.0005, 2 ** (tc / 1200));

function parseChunks(view, start, end) {
  const chunks = {};
  let pos = start;
  while (pos + 8 <= end) {
    const id = readAscii(view, pos, 4);
    const size = view.getUint32(pos + 4, true);
    const dataStart = pos + 8;
    const dataEnd = Math.min(end, dataStart + size);
    if (id === "LIST") {
      const listType = readAscii(view, dataStart, 4);
      chunks[listType] = parseChunks(view, dataStart + 4, dataEnd);
    } else {
      chunks[id] = { offset: dataStart, size: dataEnd - dataStart };
    }
    pos = dataEnd + (size & 1);
  }
  return chunks;
}

/**
 * Parse an SF2 ArrayBuffer into { info, presets, samples, sampleData }.
 * Each preset maps name -> { name, bank, program, zones: [...] }.
 */
export function parseSF2(buffer) {
  const view = new DataView(buffer);
  if (readAscii(view, 0, 4) !== "RIFF" || readAscii(view, 8, 4) !== "sfbk") {
    throw new Error("Not a valid SoundFont 2 (RIFF sfbk) file");
  }
  const totalSize = Math.min(buffer.byteLength, 8 + view.getUint32(4, true));
  const root = parseChunks(view, 12, totalSize);
  const info = {};
  if (root.INFO) {
    for (const [key, loc] of Object.entries(root.INFO)) {
      if (key === "ifil") {
        info.version = `${view.getUint16(loc.offset, true)}.${view.getUint16(loc.offset + 2, true)}`;
      } else {
        info[key] = readAscii(view, loc.offset, loc.size);
      }
    }
  }

  const smpl = root.sdta?.smpl;
  if (!smpl || !root.pdta) throw new Error("SF2 missing sdta/smpl or pdta chunks");
  const sampleData = new Int16Array(buffer, smpl.offset, Math.floor(smpl.size / 2));

  const readPhdr = () => {
    const loc = root.pdta.phdr;
    const out = [];
    for (let i = 0; i + 38 <= loc.size; i += 38) {
      const o = loc.offset + i;
      out.push({
        name: readAscii(view, o, 20),
        program: view.getUint16(o + 20, true),
        bank: view.getUint16(o + 22, true),
        bagNdx: view.getUint16(o + 24, true),
      });
    }
    return out;
  };

  const readBags = (loc) => {
    const out = [];
    for (let i = 0; i + 4 <= loc.size; i += 4) {
      out.push({ genNdx: view.getUint16(loc.offset + i, true) });
    }
    return out;
  };

  const readGens = (loc) => {
    const out = [];
    for (let i = 0; i + 4 <= loc.size; i += 4) {
      const o = loc.offset + i;
      out.push({
        oper: view.getUint16(o, true),
        raw: view.getUint16(o + 2, true),
        signed: view.getInt16(o + 2, true),
      });
    }
    return out;
  };

  const readInst = () => {
    const loc = root.pdta.inst;
    const out = [];
    for (let i = 0; i + 22 <= loc.size; i += 22) {
      const o = loc.offset + i;
      out.push({
        name: readAscii(view, o, 20),
        bagNdx: view.getUint16(o + 20, true),
      });
    }
    return out;
  };

  const readShdr = () => {
    const loc = root.pdta.shdr;
    const out = [];
    for (let i = 0; i + 46 <= loc.size; i += 46) {
      const o = loc.offset + i;
      out.push({
        name: readAscii(view, o, 20),
        start: view.getUint32(o + 20, true),
        end: view.getUint32(o + 24, true),
        loopStart: view.getUint32(o + 28, true),
        loopEnd: view.getUint32(o + 32, true),
        sampleRate: view.getUint32(o + 36, true),
        originalPitch: (() => {
          const p = view.getUint8(o + 40);
          return p === 255 ? 60 : p;
        })(),
        pitchCorrection: view.getInt8(o + 41),
        sampleLink: view.getUint16(o + 42, true),
        sampleType: view.getUint16(o + 44, true),
      });
    }
    return out;
  };

  const phdrs = readPhdr();
  const pbags = readBags(root.pdta.pbag);
  const pgens = readGens(root.pdta.pgen);
  const insts = readInst();
  const ibags = readBags(root.pdta.ibag);
  const igens = readGens(root.pdta.igen);
  const shdrs = readShdr();

  // Exclude trailing EOS sentinel
  const samples = shdrs.slice(0, -1).map((s) => ({
    ...s,
    pcm: sampleData.subarray(s.start, s.end),
    loopStartRel: Math.max(0, s.loopStart - s.start),
    loopEndRel: Math.max(0, s.loopEnd - s.start),
  }));

  const parseInstrumentZones = (instIdx) => {
    const inst = insts[instIdx];
    const nextInst = insts[instIdx + 1];
    if (!inst || !nextInst) return [];
    const defaults = {
      loKey: 0,
      hiKey: 127,
      loVel: 0,
      hiVel: 127,
      attenuationDb: 0,
      attackS: 0.005,
      decayS: 0.001,
      sustainLevel: 1,
      releaseS: 0.08,
      sampleModes: 0,
      rootKey: null,
      coarseTune: 0,
      fineTune: 0,
      scaleTuning: 100,
      sampleID: null,
    };
    const applyGen = (zone, { oper, raw, signed }) => {
      if (oper === 43) { // keyRange
        zone.loKey = raw & 0xFF;
        zone.hiKey = (raw >> 8) & 0xFF;
      } else if (oper === 44) { // velRange
        zone.loVel = raw & 0xFF;
        zone.hiVel = (raw >> 8) & 0xFF;
      } else if (oper === 48) { // initialAttenuation (centibels)
        zone.attenuationDb = signed / 10;
      } else if (oper === 34) { // attackVolEnv
        zone.attackS = timecentsToSeconds(signed);
      } else if (oper === 36) { // decayVolEnv
        zone.decayS = timecentsToSeconds(signed);
      } else if (oper === 37) { // sustainVolEnv (centibels below peak)
        zone.sustainLevel = 10 ** (-Math.max(0, Math.min(1000, signed)) / 200);
      } else if (oper === 38) { // releaseVolEnv
        zone.releaseS = timecentsToSeconds(signed);
      } else if (oper === 51) { // coarseTune (semitones)
        zone.coarseTune = signed;
      } else if (oper === 52) { // fineTune (cents)
        zone.fineTune = signed;
      } else if (oper === 54) { // sampleModes
        zone.sampleModes = raw;
      } else if (oper === 56) { // scaleTuning (cents per semitone)
        zone.scaleTuning = signed;
      } else if (oper === 58) { // overridingRootKey (-1 means not overridden)
        zone.rootKey = signed >= 0 && signed <= 127 ? signed : null;
      } else if (oper === 53) { // sampleID
        zone.sampleID = raw;
      }
    };
    const zones = [];
    let globalZone = { ...defaults };
    for (let b = inst.bagNdx; b < nextInst.bagNdx; b++) {
      const gStart = ibags[b].genNdx;
      const gEnd = ibags[b + 1]?.genNdx ?? igens.length;
      const zone = { ...globalZone };
      for (let g = gStart; g < gEnd; g++) applyGen(zone, igens[g]);
      if (zone.sampleID !== null && samples[zone.sampleID]) {
        zones.push(zone);
      } else if (b === inst.bagNdx) {
        globalZone = zone;
      }
    }
    return zones;
  };

  const presets = {};
  for (let p = 0; p < phdrs.length - 1; p++) {
    const hdr = phdrs[p];
    const nextHdr = phdrs[p + 1];
    const zones = [];
    for (let b = hdr.bagNdx; b < nextHdr.bagNdx; b++) {
      const gStart = pbags[b].genNdx;
      const gEnd = pbags[b + 1]?.genNdx ?? pgens.length;
      for (let g = gStart; g < gEnd; g++) {
        if (pgens[g].oper === 41) { // instrument
          zones.push(...parseInstrumentZones(pgens[g].raw));
        }
      }
    }
    presets[hdr.name] = {
      name: hdr.name,
      bank: hdr.bank,
      program: hdr.program,
      zones,
    };
  }

  return {
    info,
    byteLength: buffer.byteLength,
    presets,
    samples,
  };
}
