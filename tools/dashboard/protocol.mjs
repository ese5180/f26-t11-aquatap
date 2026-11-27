// Matches AquaTap 7.2.0 src/swim_gatt.c. All multibyte fields are little endian.
export const UUID = Object.freeze(Object.fromEntries(
  ['service','status','laps','control','zones','motion'].map((name,i) =>
    [name,`41717561-5461-7000-8000-${String(i+1).padStart(12,'0')}`])));
export const STAGES = ['Clear water','Wall in range','Close to wall','Turn cue','Sonar unavailable'];
export const STAGE_KEYS = ['clear','range','close','turn','fault'];
export function view(bytes) {
  if (bytes instanceof DataView) return bytes;
  if (ArrayBuffer.isView(bytes)) return new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
  return new DataView(bytes);
}
function packet(bytes,min,version=true) {
  const v=view(bytes);
  if(v.byteLength<min) throw new Error(`Incomplete Bluetooth packet: ${v.byteLength}/${min} bytes.`);
  if(version && v.getUint8(0)!==1) throw new Error('This firmware packet format is not supported.');
  return v;
}
export function decodeStatus(bytes) {
  const v=packet(bytes,12), stage=v.getUint8(1), flags=v.getUint8(2), motor=v.getUint8(3);
  if(stage>4 || motor>100) throw new Error('Invalid swim status packet.');
  const distance=v.getUint16(4,true);
  return {stage,flags,motor,distanceMm:distance===65535?null:distance,laps:v.getUint16(6,true),
    sessionMs:v.getUint32(8,true),sonarOk:!!(flags&1),hapticOk:!!(flags&2),
    logFull:!!(flags&4),testCue:!!(flags&8),imuOk:!!(flags&16)};
}
export function decodeMotion(bytes) {
  const v=packet(bytes,42),flags=v.getUint8(1),age=v.getUint32(20,true);
  const accelMg=[0,1,2].map(i=>v.getInt16(24+i*2,true));
  const gyroMdps=[0,1,2].map(i=>v.getInt32(30+i*4,true));
  return {flags,ready:!!(flags&1),valid:!!(flags&2),prototype:!!(flags&4),
    rate:v.getUint16(2,true)/10,samples:v.getUint32(4,true),errors:v.getUint32(8,true),
    strokes:v.getUint32(12,true),turns:v.getUint32(16,true),ageMs:age===0xffffffff?null:age,
    accelMg,gyroMdps,accel:accelMg.map(x=>x/1000),gyro:gyroMdps.map(x=>x/1000)};
}
export function validateZones(z) {
  const a=['rangeMm','closeMm','turnMm','hysteresisMm'].map(k=>z[k]);
  if(a.some(x=>!Number.isInteger(x))) throw new Error('Enter distances in whole millimetres.');
  if(z.rangeMm<300||z.rangeMm>6000||z.closeMm<200||z.closeMm>6000||z.turnMm<100||z.turnMm>6000||z.hysteresisMm<0||z.hysteresisMm>1000)
    throw new Error('Warning: 0.30–6 m; close: 0.20–6 m; turn: 0.10–6 m; hysteresis: 0–1 m.');
  if(!(z.turnMm<z.closeMm&&z.closeMm<z.rangeMm)) throw new Error('Use turn < close < warning distance.');
  if(z.hysteresisMm>=Math.min(z.closeMm-z.turnMm,z.rangeMm-z.closeMm))
    throw new Error('Hysteresis must be smaller than both gaps between alert distances.');
  return z;
}
export function decodeZones(bytes) {
  const v=packet(bytes,8,false);
  return validateZones({rangeMm:v.getUint16(0,true),closeMm:v.getUint16(2,true),turnMm:v.getUint16(4,true),hysteresisMm:v.getUint16(6,true)});
}
export function command(op,...args) {
  if(op===1 && args.length===0) return Uint8Array.of(1);
  if(op===2 && args.length===1 && Number.isInteger(args[0])&&args[0]>=0&&args[0]<=4) return Uint8Array.of(2,args[0]);
  if(op===3 && args.length===1 && Number.isInteger(args[0])&&args[0]>=0&&args[0]<=199) {
    const a=new Uint8Array(3); a[0]=3; new DataView(a.buffer).setUint16(1,args[0],true); return a;
  }
  if(op===4 && args.length===1) {
    const z=validateZones(args[0]),a=new Uint8Array(9),v=new DataView(a.buffer); a[0]=4;
    ['rangeMm','closeMm','turnMm','hysteresisMm'].forEach((k,i)=>v.setUint16(1+i*2,z[k],true)); return a;
  }
  throw new Error('Invalid device command.');
}
export function decodeLaps(bytes,expectedFirst) {
  const v=packet(bytes,6),n=v.getUint8(1),first=v.getUint16(2,true),logged=v.getUint16(4,true);
  if(n>80||logged>200||first!==expectedFirst||first+n>logged||v.byteLength<6+n*6)
    throw new Error('Incomplete or inconsistent lap log. Sync it again.');
  const laps=[];
  for(let i=0;i<n;i++) laps.push({index:first+i+1,wallMs:v.getUint32(6+i*6,true),turnMs:v.getUint16(10+i*6,true)});
  return {first,logged,laps};
}
export function splits(laps) {
  let previous=0;
  return laps.map(l=>{const split=l.wallMs>=previous?l.wallMs-previous:null; previous=l.wallMs;return {...l,splitMs:split};});
}
export function duration(ms) {
  if(ms==null||!Number.isFinite(ms)) return '—';
  const n=Math.max(0,Math.floor(ms/1000)),s=String(n%60).padStart(2,'0'),m=String(Math.floor(n/60)%60).padStart(2,'0');
  return n>=3600?`${Math.floor(n/3600)}:${m}:${s}`:`${m}:${s}`;
}
export function csv(rows) {
  const cell=x=>`"${String(x??'').replaceAll('"','""')}"`;
  return rows.map(row=>row.map(cell).join(',')).join('\r\n');
}
