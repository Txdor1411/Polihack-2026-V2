/* Aspectul "teren" al hartii din statia de baza. Totul de aici e optional: daca fisierul lipseste sau ceva
   esueaza, pagina ramane pe harta simpla. Nu atinge alertele, dronele, polling-ul sau confirmarea.

   1. Solul: fiecare tigla e desenata local de un shader (WebGL2) din relieful DEM: lumina de la soare, umbre
      aruncate de creste, vai mai inchise, stanca pe pantele abrupte, linii de eroziune de-a lungul pantei si
      granulatie procedurala. Unde e padure si unde e iarba se citeste din imaginile din satelit.
   2. Detalii vectoriale (ape, drumuri, poteci, cladiri 3D gri cu umbre, nume de locuri). In orase: parcuri,
      gazon si cartiere colorate in verde.
   3. Copaci 3D (conuri si coroane cu fatete, desenate de un shader propriu, cate o copie pe copac) acolo unde
      imaginea din satelit arata padure (si in padurile / parcurile din OpenStreetMap), pe o grila fixa:
      aceiasi copaci la fiecare rulare. Prin cartiere, copaci mai mici in curti si intre blocuri, mai desi
      unde satelitul vede verde. Sunt decor, nu copaci masurati.
   4. Un shader final pe tot cadrul: claritate, contrast, ton cald, vigneta. Fara animatii.

   Ca harta sa se miste usor: tiglele de sol se deseneaza intr-un worker (chiar acest fisier, incarcat a doua oara),
   imaginea lor e citita din placa video fara ca placa sa fie tinuta pe loc, si ajung la harta pe rand; copacii se
   recalculeaza in felii scurte, doar cat harta sta pe loc. */
(function () {
'use strict';

const IN_WORKER = typeof document === 'undefined';            // in worker fisierul doar deseneaza tigle de sol (vezi la sfarsit)
const SELF_URL = IN_WORKER ? '' : ((document.currentScript || {}).src || '');
const canvas2d = () => {                     // un canvas din care citim pixeli
  const cv = IN_WORKER ? new OffscreenCanvas(1, 1) : document.createElement('canvas');
  return [cv, cv.getContext('2d', { willReadFrequently: true })];
};

const RAD = Math.PI / 180;
const EMPTY = { type: 'FeatureCollection', features: [] };
const tileUrl = (t, z, x, y) => t.replace('{z}', z).replace('{x}', x).replace('{y}', y);
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const sstep = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };

// "Padure" dupa culoarea din satelit: pixel verde si inchis. Aceeasi regula coloreaza solul (in shader) si
// alege unde stau copacii (mai jos), ca sa se potriveasca. Praguri alese pe Sentinel-2 cloudless.
const FOREST = { g0: 0.08, g1: 0.28, l0: 0.165, l1: 0.215 };
function vegIndex(r, g, b) {                  // [vegetatie, padure] in 0..1, apoi indicele brut de verde; r, g, b in 0..255
  r /= 255; g /= 255; b /= 255;
  const L = 0.299 * r + 0.587 * g + 0.114 * b, gx = (g - 0.5 * (r + b)) / (L + 0.02), veg = sstep(FOREST.g0, FOREST.g1, gx);
  return [veg, veg * (1 - sstep(FOREST.l0, FOREST.l1, L)), gx];
}

function cached(max, load) {                 // cache de promisiuni; cel mai vechi iese primul, esecurile se pot reincerca
  const m = new Map();
  return key => {
    let p = m.get(key);
    if (p) { m.delete(key); m.set(key, p); return p; }
    p = load(key).catch(() => { m.delete(key); return null; });
    m.set(key, p);
    if (m.size > max) m.delete(m.keys().next().value);
    return p;
  };
}

function program(gl, vs, fs) {
  const p = gl.createProgram();
  for (const [type, src] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
    const s = gl.createShader(type);
    gl.shaderSource(s, src); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
    gl.attachShader(p, s);
  }
  gl.bindAttribLocation(p, 0, 'a');
  gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
  return p;
}

function triangle(gl) {                      // un triunghi care acopera tot cadrul
  const vao = gl.createVertexArray(), buf = gl.createBuffer();
  gl.bindVertexArray(vao);
  gl.bindBuffer(gl.ARRAY_BUFFER, buf);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0);
  gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  gl.bindVertexArray(null);
  return vao;
}

// ====================================================================================================
// 1. Relieful ca numere: tiglele DEM decodate in metri, tinute in memorie
// ====================================================================================================
function makeDem(cfg) {
  const [cv, ctx] = canvas2d();
  const get = cached(160, async key => {
    const [z, x, y] = key.split('/').map(Number);
    const r = await fetch(tileUrl(cfg.tiles, z, x, y));
    if (!r.ok) throw new Error('DEM ' + r.status);
    const bmp = await createImageBitmap(await r.blob(), { colorSpaceConversion: 'none', premultiplyAlpha: 'none' });
    const n = bmp.width;
    cv.width = cv.height = n; ctx.drawImage(bmp, 0, 0);
    if (bmp.close) bmp.close();
    const d = ctx.getImageData(0, 0, n, n).data, h = new Float32Array(n * n);
    if (cfg.encoding === 'mapbox') for (let i = 0, j = 0; i < h.length; i++, j += 4) h[i] = -10000 + (d[j] * 65536 + d[j + 1] * 256 + d[j + 2]) * 0.1;
    else for (let i = 0, j = 0; i < h.length; i++, j += 4) h[i] = d[j] * 256 + d[j + 1] + d[j + 2] / 256 - 32768;
    return { n, h };
  });
  return (z, x, y) => {
    const m = 1 << z;
    if (y < 0 || y >= m) return Promise.resolve(null);
    return get(z + '/' + (((x % m) + m) % m) + '/' + y);
  };
}

function edgeFill(c, dx, dy) {               // vecin lipsa: prelungim marginea tiglei din centru
  const n = c.n, out = new Float32Array(n * n);
  for (let j = 0; j < n; j++) {
    const row = dy < 0 ? 0 : dy > 0 ? n - 1 : j;
    for (let i = 0; i < n; i++) out[j * n + i] = c.h[row * n + (dx < 0 ? 0 : dx > 0 ? n - 1 : i)];
  }
  return out;
}

// ====================================================================================================
// 2. Shaderul de sol
// ====================================================================================================
const VS_TILE = `#version 300 es
in vec2 a; out vec2 vUv;
void main(){ vUv=vec2(a.x*0.5+0.5,0.5-a.y*0.5); gl_Position=vec4(a,0.,1.); }`;   // vUv.y=0 sus, la nord

const FS_GROUND = `#version 300 es
precision highp float; precision highp int; precision highp sampler2D;
uniform sampler2D uDem;     // mozaic 3x3 de tigle DEM, in metri
uniform sampler2D uImg;     // imaginea din satelit pentru aceeasi zona
uniform ivec3 uTile;        // x, y, z
uniform float uN;           // latura unei tigle DEM, in pixeli
uniform float uMpp;         // metri pe pixel DEM
uniform float uWorld;       // lungimea paralelei la latitudinea tiglei, in metri
uniform float uRes;         // rezolutia reala a datelor de relief, in metri
uniform float uOut;         // latura imaginii desenate, in pixeli
uniform int uLod;           // cea mai fina octava de zgomot are celule de 4 pixeli
uniform vec4 uImgRect;      // unde cade tigla in imaginea din satelit
uniform float uHasImg;
uniform vec3 uSun;          // directia spre soare (est, nord, sus)
uniform float uExag;
uniform int uStyle;         // 0 = teren, 1 = satelit
in vec2 vUv; out vec4 o;

float H(vec2 p){            // altitudinea, interpolata biliniar (texelFetch: exact, fara extensii)
  p-=0.5; vec2 f=fract(p); ivec2 i=clamp(ivec2(floor(p)),ivec2(0),ivec2(int(uN)*3-2));
  float a=texelFetch(uDem,i,0).r,b=texelFetch(uDem,i+ivec2(1,0),0).r;
  float c=texelFetch(uDem,i+ivec2(0,1),0).r,d=texelFetch(uDem,i+ivec2(1,1),0).r;
  return mix(mix(a,b,f.x),mix(c,d,f.x),f.y);
}

float hash(ivec2 c,int k){
  uint h=uint(c.x)*0x9E3779B1u^uint(c.y)*0x85EBCA77u^uint(k)*0xC2B2AE3Du;
  h^=h>>15; h*=0x2C1B3C6Du; h^=h>>12; h*=0x297A2D39u; h^=h>>15;
  return float(h>>8)*(1.0/16777216.0);
}
// Zgomot ancorat in coordonate de lume: octava k are celule de (lume / 2^k). Aceeasi valoare in orice tigla si la
// orice zoom, deci fara cusaturi intre tigle. Celulele se calculeaza cu intregi, ca sa nu pierdem precizie.
float vnoise(int k,vec2 uv){
  int d=k-uTile.z; ivec2 cell; vec2 f;
  if(d>=0){ float s=float(1<<d); vec2 p=uv*s; vec2 fl=floor(p); cell=uTile.xy*(1<<d)+ivec2(fl); f=p-fl; }
  else{ int m=1<<(-d); cell=ivec2(uTile.x>>(-d),uTile.y>>(-d)); f=(vec2(uTile.x&(m-1),uTile.y&(m-1))+uv)/float(m); }
  vec2 w=f*f*(3.0-2.0*f);
  return mix(mix(hash(cell,k),hash(cell+ivec2(1,0),k),w.x),mix(hash(cell+ivec2(0,1),k),hash(cell+ivec2(1,1),k),w.x),w.y);
}
float fbm(int k0,int k1,vec2 uv){ float a=0.5,s=0.0,t=0.0; for(int k=k0;k<=k1;k++){ s+=a*vnoise(k,uv); t+=a; a*=0.6; } return s/max(t,1e-4); }
// Acelasi zgomot, "pieptanat" de-a lungul pantei: dare inguste, ca santurile sapate de apa.
float streak(int k,vec2 uv,vec2 dir){
  float c=exp2(float(uTile.z-k)), s=0.0, w=0.0;
  for(int i=-4;i<=4;i++){ float a=1.0-abs(float(i))/5.0; s+=a*vnoise(k,uv+dir*(float(i)*0.42*c)); w+=a; }
  return s/w;
}

void main(){
  vec2 p=(vUv+1.0)*uN;
  float h0=H(p);

  // --- panta: fina (la rezolutia reala a datelor) si larga (de 4 ori mai mare)
  float e=max(1.0,uRes/uMpp), dd=e*0.7071, e4=e*4.0;
  vec2 gA=vec2(H(p+vec2(e,0.))-H(p-vec2(e,0.)),H(p+vec2(0.,e))-H(p-vec2(0.,e)))/(2.0*e);
  float da=H(p+vec2(dd,dd))-H(p-vec2(dd,dd)),db=H(p+vec2(dd,-dd))-H(p-vec2(dd,-dd));
  vec2 g=0.5*(gA+vec2(da+db,da-db)/(4.0*dd))/uMpp;          // x = urca spre est, y = urca spre sud
  vec2 gB=vec2(H(p+vec2(e4,0.))-H(p-vec2(e4,0.)),H(p+vec2(0.,e4))-H(p-vec2(0.,e4)))/(2.0*e4*uMpp);
  float slope=length(g);

  // --- forma locala: vale (pozitiv) sau creasta (negativ), la doua scari
  float r1=max(1.5,45.0/uMpp), r2=max(3.0,150.0/uMpp), c1=0.0, c2=0.0, occ=0.0;
  for(int i=0;i<8;i++){
    float a=float(i)*0.785398; vec2 dir=vec2(cos(a),sin(a));
    float u1=(H(p+dir*r1)-h0)/(r1*uMpp), u2=(H(p+dir*r2)-h0)/(r2*uMpp);
    c1+=u1; c2+=u2; occ+=max(u1,0.0)*0.5+max(u2,0.0);
  }
  c1*=0.125; c2*=0.125;
  float gully=clamp(c1*3.0+c2*4.0,0.0,1.0), ridge=clamp(-c1*3.0-c2*4.0,0.0,1.0);
  float ao=1.0/(1.0+occ*0.20*uExag);

  // --- umbre aruncate: mergem spre soare si vedem daca relieful acopera raza
  vec2 sd=normalize(vec2(uSun.x,-uSun.y));
  float tanA=uSun.z/length(uSun.xy)/1.3;
  float jit=hash(ivec2(gl_FragCoord.xy)+uTile.xy*7,77);
  float t0=max(1.0,18.0/uMpp), t1=min(uN*0.95,1600.0/uMpp), sh=1.0;
  for(int i=0;i<28;i++){
    float t=t0*pow(t1/t0,(float(i)+jit)/28.0);
    float clear=h0+t*uMpp*tanA-H(p+sd*t);
    sh=min(sh,5.0*clear/(t*uMpp)+0.2);
  }
  sh=clamp(sh,0.0,1.0); sh=sh*sh*(3.0-2.0*sh);

  // --- micro-relief procedural (datele de relief sunt prea netede pentru detaliu fin):
  //     pe pante, dare de eroziune pe directia de scurgere; pe loc drept, denivelari marunte
  int kmax=min(uTile.z+uLod,23);
  float sAmt=smoothstep(0.05,0.30,slope), hm=0.0, tex=0.0, tw=0.0;
  float wob=(vnoise(17,vUv)+vnoise(18,vUv)-1.0)*1.1;            // darele serpuiesc putin, nu sunt trase cu rigla
  vec2 fall=mat2(cos(wob),sin(wob),-sin(wob),cos(wob))*(g/max(slope,1e-4));
  for(int k=19;k<=22;k++){
    if(k>kmax) break;
    float iso=vnoise(k,vUv);
    float v=mix(iso,mix(iso,(streak(k,vUv,fall)-0.5)*2.0+0.5,0.75),sAmt)-0.5;
    hm+=v*uWorld/exp2(float(k)); tex+=v; tw+=1.0;
  }
  tex/=max(tw,1.0);
  float dm=uWorld/exp2(float(uTile.z))/uOut;                  // metri pe pixel desenat
  vec2 gm=vec2(dFdx(hm),-dFdy(hm))/dm;
  float bump=(uStyle==1?0.14:0.20)*(0.45+0.55*sAmt);
  // formele mici (creste, vai) le apasam, pantele mari le domolim: relieful se citeste fara pete mari de intuneric
  vec2 gE=(gB*0.80+(g-gB)*1.55+gm*bump)*uExag;
  vec3 n=normalize(vec3(-gE.x,gE.y,1.0));                    // (est, nord, sus)

  // --- vegetatie: din imaginea din satelit sau, fara imagine, din forma terenului
  vec3 img=texture(uImg,uImgRect.xy+vUv*uImgRect.zw).rgb;
  float L=dot(img,vec3(0.299,0.587,0.114));
  float nA=fbm(14,17,vUv), nB=fbm(18,min(kmax,21),vUv), grain=vnoise(kmax,vUv);
  float vegI=smoothstep(${FOREST.g0.toFixed(3)},${FOREST.g1.toFixed(3)},(img.g-0.5*(img.r+img.b))/(L+0.02));
  float forI=vegI*(1.0-smoothstep(${FOREST.l0.toFixed(3)},${FOREST.l1.toFixed(3)},L+(nB-0.5)*0.035));
  float vegP=clamp(0.25+0.9*n.y+0.5*gully+0.5*(nA-0.5),0.0,1.0)*0.6;
  float veg=mix(vegP,vegI,uHasImg), forest=forI*uHasImg*(1.0-smoothstep(0.75,1.05,slope));   // pe pereti abrupti nu creste padure

  // --- culoarea solului
  vec3 alb;
  float rock=smoothstep(0.55,1.00,slope);
  vec3 rockC=mix(vec3(0.85,0.82,0.76),vec3(0.63,0.60,0.55),nB);
  if(uStyle==1){
    vec3 s=mix(vec3(0.62,0.60,0.45),pow(img,vec3(0.80))*1.25,uHasImg);
    s=mix(vec3(dot(s,vec3(0.3,0.59,0.11))),s,1.15)*vec3(1.05,1.01,0.93);
    alb=mix(s,rockC*0.9,rock*0.40)*(0.92+0.16*grain)*(1.0+0.16*tex);
  }else{
    vec3 sand=mix(vec3(0.92,0.84,0.69),vec3(0.81,0.71,0.56),smoothstep(0.30,0.72,nA));
    vec3 grass=mix(vec3(0.77,0.75,0.54),vec3(0.65,0.67,0.46),smoothstep(0.30,0.75,nB));
    vec3 under=mix(vec3(0.47,0.48,0.32),vec3(0.36,0.39,0.26),nB);
    alb=mix(sand,grass,veg*0.42*(1.0-0.5*ridge));              // iarba: doar o tenta peste nisipiu
    alb=mix(alb,under,forest*0.80);                            // sub padure: sol inchis
    alb=mix(alb,alb*vec3(0.80,0.82,0.76),gully*0.8);           // vaile: mai umede, mai inchise
    alb=mix(alb,alb*1.08+0.02,ridge*0.7);                      // crestele: mai uscate, mai deschise
    alb=mix(alb,rockC,rock*(1.0-0.4*forest));                  // stanca pe pantele abrupte
    alb*=(0.94+0.12*grain)*(1.0+0.14*tex);
  }

  // --- lumina: soare (cu umbre) + cer + o lumina slaba din partea opusa, ca umbrele sa pastreze forma
  float diff=clamp((dot(n,uSun)+0.10)/1.10,0.0,1.0);
  float back=max(dot(n,normalize(vec3(-uSun.x,-uSun.y,0.6))),0.0);
  vec3 light=vec3(1.00,0.93,0.80)*1.32*diff*sh+vec3(0.60,0.70,0.88)*0.56*(0.5+0.5*n.z)*ao+vec3(0.75,0.66,0.52)*0.16*back*ao;
  if(uStyle==1) light=mix(vec3(1.1),light,0.72);              // imaginea din satelit are deja lumina ei
  vec3 lin=pow(alb,vec3(2.2))*light;
  lin=lin/(1.0+0.28*lin);
  o=vec4(pow(lin,vec3(1.0/2.2)),1.0);
}`;

// Imaginile din satelit: ca imagini (le citeste shaderul de sol) si ca pixeli cititi din JavaScript (dupa ei se aleg
// locurile copacilor; doar in pagina, workerul nu are nevoie de ei).
function makeSat(cfg) {
  if (!(cfg.sat && cfg.sat.tiles)) return { sat: null, satPixels: null };
  const sat = cached(96, async key => {
    const [z, x, y] = key.split('/').map(Number);
    const r = await fetch(tileUrl(cfg.sat.tiles, z, x, y));
    if (!r.ok) throw new Error('sat ' + r.status);
    return createImageBitmap(await r.blob());
  });
  if (IN_WORKER) return { sat, satPixels: null };
  const [pcv, pctx] = canvas2d();
  const satPixels = cached(64, async key => {
    const img = await sat(key);
    if (!img) throw new Error('fara imagine');
    pcv.width = img.width; pcv.height = img.height; pctx.drawImage(img, 0, 0);
    return { w: img.width, h: img.height, d: pctx.getImageData(0, 0, img.width, img.height).data };
  });
  return { sat, satPixels };
}

function makeGround(cfg, dem, sat, N) {      // N = latura unei tigle desenate, in pixeli
  const cv = typeof OffscreenCanvas !== 'undefined' ? new OffscreenCanvas(N, N)
    : Object.assign(document.createElement('canvas'), { width: N, height: N });
  const gl = cv.getContext('webgl2', { antialias: false, alpha: false, depth: false, stencil: false, premultipliedAlpha: false });
  if (!gl) return null;
  const prog = program(gl, VS_TILE, FS_GROUND), vao = triangle(gl);
  const U = {};
  for (const u of ['uDem', 'uImg', 'uTile', 'uN', 'uMpp', 'uWorld', 'uRes', 'uOut', 'uLod', 'uImgRect', 'uHasImg', 'uSun', 'uExag', 'uStyle'])
    U[u] = gl.getUniformLocation(prog, u);
  const demTex = gl.createTexture(), imgTex = gl.createTexture();
  const row = N * 4, px = new Uint8Array(N * row);
  let demSize = 0, lost = false, imgKey = '';
  cv.addEventListener('webglcontextlost', () => { lost = true; });
  for (const [tex, filter] of [[demTex, gl.NEAREST], [imgTex, gl.LINEAR]]) {
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, filter);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, filter);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  }
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([120, 120, 90, 255]));
  const az = cfg.fx.sunAz * RAD, alt = cfg.fx.sunAlt * RAD;
  const sun = [Math.sin(az) * Math.cos(alt), Math.cos(az) * Math.cos(alt), Math.sin(alt)];

  // Datele unei tigle: relieful ei si al celor 8 vecine, plus imaginea din satelit. Asteapta reteaua, nu atinge GL.
  async function load(z, x, y) {
    const jobs = [];
    for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) jobs.push(dem(z, x + dx, y + dy));
    const zi = sat ? Math.min(z, cfg.sat.maxzoom) : 0, d = z - zi, ik = zi + '/' + (x >> d) + '/' + (y >> d);
    const [tiles, img] = await Promise.all([Promise.all(jobs), sat ? sat(ik) : null]);
    if (!tiles[4]) throw new Error('fara relief pentru tigla ' + z + '/' + x + '/' + y);
    return { tiles, img, ik, d };
  }
  // Desenarea: sincrona pana la citirea pixelilor, ca nicio alta tigla sa nu se amestece in starea GL. Intoarce o promisiune.
  function draw(style, z, x, y, data) {
    if (lost) throw new Error('context WebGL pierdut');
    const tiles = data.tiles, img = data.img, d = data.d, c = tiles[4], n = c.n;
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, demTex);
    if (demSize !== n * 3) { gl.texImage2D(gl.TEXTURE_2D, 0, gl.R32F, n * 3, n * 3, 0, gl.RED, gl.FLOAT, null); demSize = n * 3; }
    for (let i = 0; i < 9; i++) {
      const t = tiles[i], dx = i % 3 - 1, dy = Math.floor(i / 3) - 1;
      gl.texSubImage2D(gl.TEXTURE_2D, 0, (dx + 1) * n, (dy + 1) * n, n, n, gl.RED, gl.FLOAT, t && t.n === n ? t.h : edgeFill(c, dx, dy));
    }
    gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, imgTex);
    if (img && imgKey !== data.ik) {            // tiglele vecine folosesc de obicei aceeasi imagine: o incarcam o singura data
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img); imgKey = data.ik;
    }
    const lat = Math.atan(Math.sinh(Math.PI * (1 - 2 * (y + 0.5) / (1 << z)))), world = 40075016.686 * Math.cos(lat), k = 1 << d;
    gl.viewport(0, 0, N, N);
    gl.useProgram(prog); gl.bindVertexArray(vao);
    gl.uniform1i(U.uDem, 0); gl.uniform1i(U.uImg, 1);
    gl.uniform3i(U.uTile, x, y, z);
    gl.uniform1f(U.uN, n); gl.uniform1f(U.uMpp, world / (n * (1 << z))); gl.uniform1f(U.uWorld, world);
    gl.uniform1f(U.uRes, cfg.dem.resolution || 28); gl.uniform1f(U.uOut, N); gl.uniform1i(U.uLod, Math.round(Math.log2(N)) - 2);
    gl.uniform4f(U.uImgRect, (x - ((x >> d) << d)) / k, (y - ((y >> d) << d)) / k, 1 / k, 1 / k);
    gl.uniform1f(U.uHasImg, img ? 1 : 0);
    gl.uniform3f(U.uSun, sun[0], sun[1], sun[2]);
    gl.uniform1f(U.uExag, cfg.fx.shade || 1.6);
    gl.uniform1i(U.uStyle, style === 'sat' ? 1 : 0);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    return readBack();
  }
  // Imaginea pleaca spre harta ca pixeli obisnuiti. Cititi pe loc (readPixels in memorie, sau transferToImageBitmap,
  // pe care Safari il citeste inapoi cand harta il pune in textura), placa video se opreste pana termina, iar harta,
  // care deseneaza pe aceeasi placa, asteapta dupa ea: de acolo veneau poticnelile la miscare. Asa ca pixelii sunt
  // copiati intai intr-un buffer al placii video (nu asteapta nimeni) si luati de acolo cand placa spune ca e gata.
  const packs = [];
  function readBack() {
    const flip = () => {                         // WebGL numara randurile de jos in sus
      const out = new Uint8ClampedArray(px.length);
      for (let r = 0; r < N; r++) out.set(px.subarray((N - 1 - r) * row, (N - r) * row), r * row);
      return createImageBitmap(new ImageData(out, N, N));
    };
    let buf = packs.pop();
    const fresh = !buf;
    if (fresh) buf = gl.createBuffer();
    gl.bindBuffer(gl.PIXEL_PACK_BUFFER, buf);
    if (fresh) gl.bufferData(gl.PIXEL_PACK_BUFFER, px.length, gl.STREAM_READ);
    gl.readPixels(0, 0, N, N, gl.RGBA, gl.UNSIGNED_BYTE, 0);
    gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null);
    const sync = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0);
    gl.flush();
    return new Promise((resolve, reject) => {
      const t0 = Date.now();
      const poll = () => {
        try {
          if (lost) throw new Error('context WebGL pierdut');
          const s = sync ? gl.clientWaitSync(sync, 0, 0) : gl.CONDITION_SATISFIED;
          if (s === gl.TIMEOUT_EXPIRED && Date.now() - t0 < 4000) { setTimeout(poll, 4); return; }
          if (sync) gl.deleteSync(sync);
          gl.bindBuffer(gl.PIXEL_PACK_BUFFER, buf);
          gl.getBufferSubData(gl.PIXEL_PACK_BUFFER, 0, px);
          gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null);
          packs.push(buf);
          resolve(flip());
        } catch (e) { reject(e); }
      };
      setTimeout(poll, 0);
    });
  }
  function dispose() {                         // elibereaza contextul WebGL
    lost = true;
    const e = gl.getExtension('WEBGL_lose_context');
    if (e) e.loseContext();
  }
  return { load, draw, dispose, isLost: () => lost };
}

// Cine deseneaza tiglele de sol. De preferat un worker: pagina nu mai sta dupa incarcarea reliefului in placa video
// si dupa shader tocmai cand harta se misca. Fara worker (browser mai vechi) sau daca el cade, le deseneaza pagina,
// ca inainte. In ambele cazuri harta primeste tiglele pe rand: una pe cadru cat se misca, trei cand sta.
function groundService(map, cfg, dem, sat, N) {
  let local = makeGround(cfg, dem, sat, N);   // si proba ca solul se poate desena aici (WebGL2, shaderul se compileaza)
  if (!local) return null;
  const stats = { worker: 'off', fromWorker: 0, fromPage: 0 };
  const pending = new Map(), inbox = [];
  let worker = null, nextId = 1, scheduled = false, initTimer = 0;
  const aborted = () => new DOMException('anulat', 'AbortError');
  const deliver = () => {
    scheduled = false;
    for (let k = map.isMoving() ? 1 : 3; k > 0 && inbox.length; k--) inbox.shift()();
    if (inbox.length) schedule();
  };
  const schedule = () => {
    if (scheduled) return;
    scheduled = true;
    if (document.hidden) setTimeout(deliver, 50); else requestAnimationFrame(deliver);
  };
  const drawHere = job => {                    // pe firul paginii
    if (!local) { try { local = makeGround(cfg, dem, sat, N); } catch (e) { local = null; } }
    if (!local) { job.done = true; job.reject(new Error('solul nu poate fi desenat')); return; }
    const g = local;
    g.load(job.z, job.x, job.y).then(data => {
      if (job.done) return;
      inbox.push(() => {
        if (job.done) return;
        job.done = true;
        try { g.draw(job.style, job.z, job.x, job.y, data).then(job.resolve, job.reject); stats.fromPage++; }
        catch (e) { job.reject(e); }
      });
      schedule();
    }, e => { if (!job.done) { job.done = true; job.reject(e); } });
  };
  const die = why => {                         // workerul nu merge: tot ce astepta la el trece pe firul paginii
    if (!worker) return;
    clearTimeout(initTimer);
    try { worker.terminate(); } catch (e) { /* era deja oprit */ }
    worker = null; stats.worker = 'failed';
    console.warn('solul se deseneaza pe firul paginii:', why);
    const jobs = [...pending.values()];
    pending.clear();
    for (const job of jobs) drawHere(job);
  };
  try {
    if (SELF_URL && typeof Worker !== 'undefined' && typeof OffscreenCanvas !== 'undefined') {
      worker = new Worker(SELF_URL);
      stats.worker = 'starting';
      worker.onmessage = e => {
        const m = e.data;
        if (m.t === 'ready') {
          clearTimeout(initTimer);
          if (!m.ok) { die(m.err || 'fara WebGL2 in worker'); return; }
          stats.worker = 'on';
          if (local) { local.dispose(); local = null; }        // contextul din pagina nu mai e de folos
        } else if (m.t === 'tile' && m.err) {
          const job = pending.get(m.id);
          if (job && pending.delete(m.id) && !job.done) { job.done = true; job.reject(new Error(m.err)); }
        } else if (m.t === 'tile') {
          inbox.push(() => {
            const job = pending.get(m.id);
            pending.delete(m.id);
            if (worker) worker.postMessage({ t: 'more' });
            if (job && !job.done) { job.done = true; stats.fromWorker++; job.resolve(m.bmp); }
            else if (m.bmp.close) m.bmp.close();
          });
          schedule();
        } else if (m.t === 'dead') die(m.err || 'context WebGL pierdut');
      };
      worker.onerror = e => { if (e && e.preventDefault) e.preventDefault(); die((e && e.message) || 'eroare in worker'); };
      worker.postMessage({ t: 'init', cfg: { dem: cfg.dem, sat: cfg.sat, fx: cfg.fx }, N });
      initTimer = setTimeout(() => { if (stats.worker === 'starting') die('nu a pornit la timp'); }, 8000);
    }
  } catch (e) { worker = null; stats.worker = 'off'; }

  function render(style, z, x, y, signal) {
    return new Promise((resolve, reject) => {
      if (signal && signal.aborted) { reject(aborted()); return; }
      const job = { id: nextId++, style, z, x, y, resolve, reject, done: false };
      if (signal) signal.addEventListener('abort', () => {
        if (job.done) return;
        job.done = true; reject(aborted());
        if (pending.delete(job.id) && worker) worker.postMessage({ t: 'abort', id: job.id });
      }, { once: true });
      if (worker) { pending.set(job.id, job); worker.postMessage({ t: 'tile', id: job.id, style, z, x, y }); }
      else drawHere(job);
    });
  }
  return { render, stats };
}

// ====================================================================================================
// 3. Detalii vectoriale: ape, drumuri, cladiri, nume
// ====================================================================================================
const ROADS = ['motorway', 'trunk', 'primary', 'secondary', 'tertiary', 'minor', 'service'];
const PAVED = ['commercial', 'industrial', 'retail', 'garages', 'railway', 'bus_station'];                 // mai mult asfalt si hale
const LIVED = ['residential', 'school', 'university', 'college', 'kindergarten', 'hospital', 'library'];   // cartiere: curti, gradini
const GREEN_USE = ['cemetery', 'pitch', 'playground', 'zoo'];                                              // verde din stratul landuse
const GREEN_COVER = ['park', 'garden', 'village_green', 'recreation_ground', 'golf_course', 'grass', 'flowerbed', 'allotments', 'shrubbery'];
// tentele puse peste sol: [opacitate pe "teren", opacitate pe "satelit" (acolo imaginea are deja culorile ei)]
const TINT = { 'fx-town': [0.30, 0.05], 'fx-urban': [0.40, 0.10], 'fx-resid': [0.34, 0.07], 'fx-green': [0.58, 0.16], 'fx-green-use': [0.50, 0.14] };

function addVector(map, cfg, ids) {
  map.addSource('omt', { type: 'vector', url: cfg.vector.url });
  const cls = c => ['match', ['get', 'class'], c, true, false];
  const add = (layer, before) => { map.addLayer(Object.assign({ source: 'omt' }, layer), before); ids.push(layer.id); };
  const round = { 'line-cap': 'round', 'line-join': 'round' };
  const zw = (a, b, c) => ['interpolate', ['exponential', 1.7], ['zoom'], 10, a, 14, b, 18, c];
  const roadW = ['match', ['get', 'class'], ['motorway', 'trunk'], 3.2, 'primary', 2.7, 'secondary', 2.2, 'tertiary', 1.8, 'minor', 1.3, 0.9];

  // --- pe sol (se muleaza pe relief)
  const tint = (id, layer, filter, color) => add({ id, type: 'fill', 'source-layer': layer, filter, paint: { 'fill-color': color, 'fill-opacity': TINT[id][0] } }, 'a-overlay');
  tint('fx-town', 'landuse', cls(['suburb']), '#7ba862');      // tot ce tine de un cartier de oras (si dealurile, pajistile din el): verde deschis
  tint('fx-urban', 'landuse', cls(PAVED), '#a4a5a1');          // zone pavate: gri
  tint('fx-resid', 'landuse', cls(LIVED), '#7ba862');          // cartiere: tenta verde (curti, gradini, spatii dintre blocuri)
  tint('fx-green', 'landcover', ['all', cls(['grass']), ['match', ['get', 'subclass'], GREEN_COVER, true, false]], '#70a252');   // parcuri, gazon
  tint('fx-green-use', 'landuse', cls(GREEN_USE), '#7aa35a');  // cimitire, terenuri de sport, locuri de joaca
  if (!(cfg.sat && cfg.sat.tiles))            // fara imagini din satelit, padurile se vad doar din OpenStreetMap
    add({ id: 'fx-wood', type: 'fill', 'source-layer': 'landcover', filter: cls(['wood']), paint: { 'fill-color': '#39452a', 'fill-opacity': 0.5 } }, 'a-overlay');
  add({ id: 'fx-water', type: 'fill', 'source-layer': 'water', paint: { 'fill-color': '#4f7181' } }, 'a-overlay');
  add({ id: 'fx-waterway', type: 'line', 'source-layer': 'waterway', layout: round,
        paint: { 'line-color': '#5f8797', 'line-opacity': 0.9, 'line-width': zw(0.6, 1.6, 7) } }, 'a-overlay');
  add({ id: 'fx-road-case', type: 'line', 'source-layer': 'transportation', filter: cls(ROADS), layout: round,
        paint: { 'line-color': '#241f17', 'line-opacity': 0.5, 'line-width': zw(['*', roadW, 0.7], ['+', ['*', roadW, 1.2], 1.6], ['+', ['*', roadW, 7], 3]) } }, 'a-overlay');
  add({ id: 'fx-road', type: 'line', 'source-layer': 'transportation', filter: cls(ROADS), layout: round,
        paint: { 'line-color': '#f4f2ec', 'line-width': zw(['*', roadW, 0.4], ['*', roadW, 1.2], ['*', roadW, 7]) } }, 'a-overlay');
  add({ id: 'fx-track', type: 'line', 'source-layer': 'transportation', filter: cls(['track']), minzoom: 12,
        paint: { 'line-color': '#eadfc4', 'line-opacity': 0.85, 'line-width': zw(0.6, 1.2, 4), 'line-dasharray': [3, 1.4] } }, 'a-overlay');
  add({ id: 'fx-path', type: 'line', 'source-layer': 'transportation', filter: cls(['path']), minzoom: 13,
        paint: { 'line-color': '#f6eedb', 'line-opacity': 0.75, 'line-width': zw(0.5, 0.9, 3), 'line-dasharray': [1.6, 1.4] } }, 'a-overlay');
  add({ id: 'fx-rail', type: 'line', 'source-layer': 'transportation', filter: cls(['rail']), minzoom: 11,
        paint: { 'line-color': '#3d382f', 'line-opacity': 0.7, 'line-width': zw(0.5, 1.1, 3) } }, 'a-overlay');
  // umbra cladirilor: amprenta lor, deplasata cu ~11 m in partea opusa soarelui (x = spre est, y = spre sud)
  const az = cfg.fx.sunAz * RAD, shx = -Math.sin(az), shy = Math.cos(az);
  add({ id: 'fx-bldg-shadow', type: 'fill', 'source-layer': 'building', minzoom: 13.5,
        paint: { 'fill-color': '#14120d', 'fill-opacity': 0.40, 'fill-antialias': false, 'fill-translate-anchor': 'map',
                 'fill-translate': ['interpolate', ['exponential', 2], ['zoom'], 13, ['literal', [2.26 * shx, 2.26 * shy]],
                                    19, ['literal', [144 * shx, 144 * shy]]] } }, 'a-overlay');

  // --- in 3D
  add({ id: 'fx-bldg', type: 'fill-extrusion', 'source-layer': 'building', minzoom: 13.5,
        paint: { 'fill-extrusion-color': ['match', ['%', ['round', ['coalesce', ['get', 'render_height'], 5]], 3], 0, '#c6cbd1', 1, '#b9c0c9', '#d1d5da'],
                 'fill-extrusion-height': ['coalesce', ['get', 'render_height'], 5],
                 'fill-extrusion-base': ['coalesce', ['get', 'render_min_height'], 0],
                 'fill-extrusion-vertical-gradient': true } });
}

function addLabels(map, cfg, ids) {           // peste tot restul; fara fonturi configurate nu punem nume
  if (!cfg.vector.glyphs) return;
  const add = layer => { map.addLayer(Object.assign({ source: 'omt' }, layer)); ids.push(layer.id); };
  const text = { 'text-color': '#fbf5e6', 'text-halo-color': '#1b1e1acc', 'text-halo-width': 1.4 };
  add({ id: 'fx-road-name', type: 'symbol', 'source-layer': 'transportation_name', minzoom: 14.5,
        layout: { 'symbol-placement': 'line', 'text-field': ['coalesce', ['get', 'name'], ''], 'text-font': ['Noto Sans Regular'], 'text-size': 11, 'text-letter-spacing': 0.04 },
        paint: Object.assign({}, text, { 'text-opacity': 0.9 }) });
  const nm = ['coalesce', ['get', 'name'], ''], ele = ['concat', ['to-string', ['get', 'ele']], ' m'];
  add({ id: 'fx-peak', type: 'symbol', 'source-layer': 'mountain_peak', minzoom: 11, filter: ['any', ['has', 'name'], ['has', 'ele']],
        layout: { 'text-field': ['case', ['all', ['has', 'name'], ['has', 'ele']], ['concat', nm, '\n', ele], ['has', 'ele'], ele, nm],
                  'text-font': ['Noto Sans Regular'], 'text-size': 11, 'text-max-width': 8 },
        paint: text });
  add({ id: 'fx-place', type: 'symbol', 'source-layer': 'place',
        filter: ['match', ['get', 'class'], ['city', 'town', 'village', 'hamlet', 'suburb', 'quarter', 'neighbourhood'], true, false],
        layout: { 'text-field': ['coalesce', ['get', 'name'], ''], 'text-font': ['Noto Sans Bold'], 'text-transform': 'uppercase', 'text-letter-spacing': 0.1,
                  'text-max-width': 9, 'text-size': ['match', ['get', 'class'], 'city', 16, 'town', 14, 'village', 12.5, 11] },
        paint: text });
}

// ====================================================================================================
// 4. Copaci 3D
// ====================================================================================================
const CONIFER = ['#3b6242', '#34583c', '#446a43', '#305341'];
const BROADLEAF = ['#71894a', '#7d9452', '#687f43', '#899a5a'];
const BUSH = ['#86945a', '#798a50', '#8f9b62'];
const TOWN = ['#5f9047', '#6b9c4f', '#588741', '#76a558'];   // copacii din parcuri si curti: un verde mai proaspat
const ROAD_M = { motorway: 16, trunk: 14, primary: 12, secondary: 11, tertiary: 10, minor: 8, service: 5, track: 4, path: 2.5, rail: 6 };
const EARTH = 2 * Math.PI * 6371008.8;        // circumferinta Pamantului, cum o socoteste MapLibre cand transforma metri
const SLICE_MS = 6;                           // cat lucreaza recalcularea copacilor fara pauza
const STALE = { stale: true };                // recalculare depasita de una mai noua
const rgb = c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16) / 255);
const mercX = lon => (lon + 180) / 360, mercY = lat => (1 - Math.asinh(Math.tan(lat * RAD)) / Math.PI) / 2;

function ihash(a, b, s) {                     // numar "la intamplare" in [0,1), acelasi mereu pentru aceeasi celula
  let h = Math.imul(a, 0x9E3779B1) ^ Math.imul(b, 0x85EBCA77) ^ Math.imul(s, 0xC2B2AE3D);
  h ^= h >>> 15; h = Math.imul(h, 0x2C1B3C6D); h ^= h >>> 12; h = Math.imul(h, 0x297A2D39); h ^= h >>> 15;
  return (h >>> 8) / 16777216;
}

// Formele copacilor: triunghiuri cu fete plane, [x, y, z, nx, ny, nz] pentru fiecare colt. Raza 1, inaltimea 1.
function meshOf(tris) {
  const out = [];
  for (const [a, b, c] of tris) {
    const u = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], v = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
    const n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
    const out3 = [(a[0] + b[0] + c[0]) / 3, (a[1] + b[1] + c[1]) / 3, (a[2] + b[2] + c[2]) / 3 - 0.45];   // dinspre mijlocul formei
    const s = (n[0] * out3[0] + n[1] * out3[1] + n[2] * out3[2] < 0 ? -1 : 1) / (Math.hypot(n[0], n[1], n[2]) || 1);
    for (const p of [a, b, c]) out.push(p[0], p[1], p[2], n[0] * s, n[1] * s, n[2] * s);
  }
  return new Float32Array(out);
}
function coneMesh(sides) {                    // brad: un con cu fete
  const tris = [];
  for (let i = 0; i < sides; i++) {
    const a = i / sides * 2 * Math.PI, b = (i + 1) / sides * 2 * Math.PI;
    tris.push([[Math.cos(a), Math.sin(a), 0], [Math.cos(b), Math.sin(b), 0], [0, 0, 1]]);
  }
  return meshOf(tris);
}
function blobMesh() {                         // foios sau tufa: o coroana cu fatete neregulate
  const n = 6, A = [], B = [], bot = [0, 0, 0.12], top = [0.08, -0.05, 1], tris = [];
  const ra = [0.94, 1.0, 0.84, 0.98, 0.88, 1.0], rb = [0.78, 0.64, 0.76, 0.68, 0.80, 0.66];
  for (let i = 0; i < n; i++) {
    const a = i / n * 2 * Math.PI, b = (i + 0.5) / n * 2 * Math.PI;
    A.push([Math.cos(a) * ra[i], Math.sin(a) * ra[i], 0.42 + (i % 2 ? 0.07 : -0.05)]);
    B.push([Math.cos(b) * rb[i], Math.sin(b) * rb[i], 0.78 + (i % 3 - 1) * 0.05]);
  }
  for (let i = 0; i < n; i++) {
    const j = (i + 1) % n;
    tris.push([bot, A[j], A[i]], [A[i], A[j], B[i]], [A[j], B[j], B[i]], [B[i], B[j], top]);
  }
  return meshOf(tris);
}

// Shaderul copacilor: fiecare copac e o copie a formei, asezata, rotita si scalata din datele lui (instantiere).
// Lumina e aceeasi ca la sol: soare cald (stins daca muntele il umbreste) + cer rece, mai inchis spre baza.
const VS_TREE = `#version 300 es
precision highp float;
layout(location=0) in vec3 aPos;
layout(location=1) in vec3 aNor;
layout(location=2) in vec4 iA;      // est, sud (metri fata de ancora), altitudinea solului, rotire
layout(location=3) in vec4 iB;      // raza, inaltime, cat soare primeste (0..1), nefolosit
layout(location=4) in vec3 iC;      // culoare
uniform mat4 uM; uniform vec3 uSun; uniform float uTerr;
out vec3 vCol;
void main(){
  float c=cos(iA.w), s=sin(iA.w); mat2 r=mat2(c,s,-s,c);
  gl_Position=uM*vec4(iA.xy+r*aPos.xy*iB.x, iA.z*uTerr+(aPos.z-0.07)*iB.y, 1.0);
  vec2 nh=r*aNor.xy;
  vec3 n=normalize(vec3(nh.x/iB.x,-nh.y/iB.x,aNor.z/iB.y));         // (est, nord, sus)
  vec3 light=vec3(1.00,0.93,0.80)*1.50*max(dot(n,uSun),0.0)*iB.z+vec3(0.60,0.70,0.88)*0.70*(0.60+0.40*n.z);
  vec3 lin=pow(iC,vec3(2.2))*light*mix(0.55,1.0,aPos.z);
  lin=lin/(1.0+0.28*lin);
  vCol=pow(lin,vec3(1.0/2.2));
}`;
const FS_TREE = `#version 300 es
precision mediump float;
in vec3 vCol; out vec4 o;
void main(){ o=vec4(vCol,1.0); }`;

function makeTrees(map, cfg, getRoute, ids, satPixels, dem) {
  const T = cfg.fx.trees, S = T.spacing, kx = 111320 * Math.cos(cfg.center[1] * RAD), ky = 110540;
  const az = cfg.fx.sunAz * RAD, alt = cfg.fx.sunAlt * RAD;
  const sun = [Math.sin(az) * Math.cos(alt), Math.cos(az) * Math.cos(alt), Math.sin(alt)];
  const sx = -Math.sin(az), sy = -Math.cos(az);                                   // incotro cade umbra (est, nord)
  const tanA = Math.tan(alt) / 1.3;                                               // ca in shaderul de sol
  const zs = cfg.sat ? Math.min(cfg.sat.maxzoom, 14) : 0;                         // zoom-ul imaginilor citite
  const ze = Math.min(cfg.dem.maxzoom, 14);                                       // zoom-ul reliefului citit pentru copaci (cel folosit si de harta)
  let maskW = 0, osmM = null, livedM = null, blockM = null, keys = new Float64Array(1 << 14);     // masca zonei (vezi update)
  const PAL = [CONIFER.map(rgb), BROADLEAF.map(rgb), BUSH.map(rgb)], TOWN_PAL = TOWN.map(rgb);
  const townK = T.urban === undefined ? 0.8 : +T.urban;
  let key = '', enabled = false, seq = 0, tilesSeen = 0;

  // --- umbrele: elipse intinse pe sol (strat obisnuit, se muleaza pe relief)
  map.addSource('fx-trees', { type: 'geojson', data: EMPTY, tolerance: 0, buffer: 16, maxzoom: 15 });
  map.addLayer({ id: 'fx-tree-shadow', type: 'fill', source: 'fx-trees', minzoom: T.minZoom,
                 paint: { 'fill-color': '#17170d', 'fill-opacity': 0.34, 'fill-antialias': false } }, 'a-overlay');
  ids.push('fx-tree-shadow');
  map.on('sourcedata', e => { if (e.sourceId === 'omt' && e.tile) tilesSeen++; });

  // --- copacii: strat propriu, desenat direct cu WebGL peste relief
  const sets = [{ mesh: coneMesh(6), data: new Float32Array(0), count: 0 }, { mesh: blobMesh(), data: new Float32Array(0), count: 0 }];
  const M = new Float32Array(16);
  let prog = null, U = null, anchor = [0.5, 0.5, 1], dirty = false, failed = false;
  function init(gl) {
    if (typeof WebGL2RenderingContext === 'undefined' || !(gl instanceof WebGL2RenderingContext)) throw new Error('fara WebGL2');
    prog = program(gl, VS_TREE, FS_TREE);
    U = { m: gl.getUniformLocation(prog, 'uM'), sun: gl.getUniformLocation(prog, 'uSun'), terr: gl.getUniformLocation(prog, 'uTerr') };
    for (const s of sets) {
      s.vao = gl.createVertexArray(); s.inst = gl.createBuffer();
      gl.bindVertexArray(s.vao);
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, s.mesh, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 24, 0);
      gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 3, gl.FLOAT, false, 24, 12);
      gl.bindBuffer(gl.ARRAY_BUFFER, s.inst);
      for (const [loc, size, off] of [[2, 4, 0], [3, 4, 16], [4, 3, 32]]) {       // 11 numere pe copac
        gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, size, gl.FLOAT, false, 44, off); gl.vertexAttribDivisor(loc, 1);
      }
    }
    gl.bindVertexArray(null);
  }
  const layer = {
    id: 'fx-trees', type: 'custom', renderingMode: '3d',
    render(gl, args) {
      if (!enabled || failed) return;
      try {
        if (!prog) init(gl);
        if (dirty) {
          for (const s of sets) { gl.bindBuffer(gl.ARRAY_BUFFER, s.inst); gl.bufferData(gl.ARRAY_BUFFER, s.data, gl.DYNAMIC_DRAW); s.count = s.data.length / 11; }
          dirty = false;
        }
        if (!sets[0].count && !sets[1].count) return;
        // de la metri in jurul ancorei la ecran: matricea hartii (precizie dubla) x mutare la ancora x scara
        const mm = args.defaultProjectionData.mainMatrix, s = 1 / anchor[2], sz = 1 / (EARTH * Math.cos(map.getCenter().lat * RAD));
        for (let i = 0; i < 4; i++) {
          M[i] = mm[i] * s; M[4 + i] = mm[4 + i] * s; M[8 + i] = mm[8 + i] * sz;
          M[12 + i] = mm[i] * anchor[0] + mm[4 + i] * anchor[1] + mm[12 + i];
        }
        gl.useProgram(prog);
        gl.uniformMatrix4fv(U.m, false, M);
        gl.uniform3f(U.sun, sun[0], sun[1], sun[2]);
        gl.uniform1f(U.terr, map.getTerrain() ? 1 : 0);                           // in 2D copacii stau pe harta plata
        gl.disable(gl.BLEND); gl.disable(gl.CULL_FACE);
        for (const st of sets) if (st.count) { gl.bindVertexArray(st.vao); gl.drawArraysInstanced(gl.TRIANGLES, 0, st.mesh.length / 6, st.count); }
        gl.bindVertexArray(null);
      } catch (e) {
        failed = true; console.warn('copacii 3D au fost opriti:', e);
        setTimeout(() => { const src = map.getSource('fx-trees'); if (src) src.setData(EMPTY); }, 0);
      }
    }
  };
  map.addLayer(layer);

  const r7 = v => Math.round(v * 1e7) / 1e7;   // ~1 cm: destul pentru o umbra, iar datele trimise hartii sunt de doua ori mai scurte
  function shadows(out, pts, from, to) {       // o elipsa turtita langa fiecare copac, in partea opusa soarelui
    for (let k = from; k < to; k++) {
      const t = pts[k], ring = [], d = t.H * 0.40;
      for (let i = 0; i < 8; i++) {
        const a = i * Math.PI / 4, u = Math.cos(a) * t.R * 1.45 + d, v = Math.sin(a) * t.R * 0.95;
        ring.push([r7((t.x + sx * u - sy * v) / kx), r7((t.y + sy * u + sx * v) / ky)]);
      }
      ring.push(ring[0]);
      out.push({ type: 'Feature', properties: {}, geometry: { type: 'Polygon', coordinates: [ring] } });
    }
  }

  async function update() {
    if (!enabled || failed || !map.getSource('omt')) return;
    const z = map.getZoom(), src = map.getSource('fx-trees');
    const clear = () => { src.setData(EMPTY); sets[0].data = sets[1].data = new Float32Array(0); dirty = true; fx.treeCount = 0; map.triggerRepaint(); };
    if (z < T.minZoom) { if (key !== 'gol') { key = 'gol'; seq++; clear(); } return; }
    // zona cu copaci: un cerc cu raza putin peste distanta pana la camera, impins inainte cand harta e
    // inclinata (in fata se vede mult mai departe decat in spate)
    const c = map.getCenter(), camPx = map.getContainer().clientHeight / 2 / Math.tan(map.getVerticalFieldOfView() * RAD / 2);
    const dist = camPx * 40075016.686 * Math.cos(c.lat * RAD) / (512 * Math.pow(2, z)), R = clamp(1.2 * dist, 450, T.radius);
    const br = map.getBearing() * RAD, fwd = R * 0.4 * Math.sin(map.getPitch() * RAD);
    const cx = c.lng * kx + Math.sin(br) * fwd, cy = c.lat * ky + Math.cos(br) * fwd;
    const k2 = [Math.round(cx / (R / 4)), Math.round(cy / (R / 4)), Math.round(z * 2), tilesSeen, (getRoute() || []).length].join(',');
    if (k2 === key) return;
    key = k2;
    const my = ++seq, t0 = performance.now();
    // Lucram in felii scurte, cu pauze intre ele, ca pagina sa raspunda imediat la o atingere; cat harta se misca,
    // stam pe loc. Daca intre timp a pornit o recalculare mai noua, ramane ea.
    let slice = t0, work = 0;
    const due = () => performance.now() - slice > SLICE_MS;
    const breathe = async () => {
      work += performance.now() - slice;
      do { await new Promise(r => setTimeout(r, map.isMoving() ? 120 : 0)); if (my !== seq) throw STALE; } while (map.isMoving());
      slice = performance.now();
    };

    // --- masca zonei: trei grile de octeti (un pixel = res metri), umplute aici linie cu linie. Canvasul 2D e prea
    //     lent cand sunt zeci de mii de cladiri.
    //     osmM = verde din OpenStreetMap (1 tufaris, 2 parc / gradina / cimitir, 3 padure); livedM = cartier locuit;
    //     blockM = loc ocupat (1 marginea drumului: incap doar copacii mici de oras; 2 drum, apa, culoarul traseului;
    //     3 cladire)
    const res = Math.max(1, 2 * R / 1800), W = Math.ceil(2 * R / res), x0 = cx - R, y1 = cy + R;
    if (W !== maskW) { maskW = W; osmM = new Uint8Array(W * W); livedM = new Uint8Array(W * W); blockM = new Uint8Array(W * W); }
    else { osmM.fill(0); livedM.fill(0); blockM.fill(0); }
    const PX = lon => (lon * kx - x0) / res, PY = lat => (y1 - lat * ky) / res;
    const fillPoly = (rings, buf, val) => {     // un poligon cu gaurile lui (regula par-impar): pe unde il taie fiecare linie de pixeli
      let xa = Infinity, xb = -Infinity, ya = Infinity, yb = -Infinity;
      for (const pt of rings[0]) { const x = PX(pt[0]), y = PY(pt[1]); if (x < xa) xa = x; if (x > xb) xb = x; if (y < ya) ya = y; if (y > yb) yb = y; }
      if (xb < 0 || xa > W || yb < 0 || ya > W) return;
      let n = 0;
      for (const ring of rings) {
        const last = ring[ring.length - 1];
        let px = PX(last[0]), py = PY(last[1]);
        for (let i = 0; i < ring.length; i++) {
          const qx = PX(ring[i][0]), qy = PY(ring[i][1]);
          if (py !== qy) {
            const j0 = Math.max(0, Math.ceil(Math.min(py, qy) - 0.5)), j1 = Math.min(W - 1, Math.ceil(Math.max(py, qy) - 0.5) - 1), k = (qx - px) / (qy - py);
            if (n + j1 - j0 + 1 > keys.length) { const big = new Float64Array(2 * (n + j1 - j0 + 1)); big.set(keys.subarray(0, n)); keys = big; }
            for (let j = j0; j <= j1; j++) keys[n++] = j * 4096 + clamp(px + (j + 0.5 - py) * k, 0, W);     // (linia, x) intr-un singur numar
          }
          px = qx; py = qy;
        }
      }
      const srt = keys.subarray(0, n).sort();
      for (let i = 0; i + 1 < n; i += 2) {
        const j = Math.floor(srt[i] / 4096);
        if (srt[i + 1] >= (j + 1) * 4096) { i--; continue; }    // linie cu numar impar de treceri (nu ar trebui sa apara)
        const a = Math.ceil(srt[i] - j * 4096 - 0.5), b = Math.min(W, Math.ceil(srt[i + 1] - j * 4096 - 0.5));
        if (b > a) buf.fill(val, j * W + a, j * W + b);
      }
    };
    const thick = (line, r1, v1, r2, v2) => {   // linie groasa in blockM: pana la r2 pixeli de ea scrie v2, de acolo pana la r1 scrie v1
      const ra = Math.max(r1, 0.75), q1 = ra * ra, q2 = r2 * r2;
      for (let sg = 1; sg < line.length; sg++) {
        const ax0 = PX(line[sg - 1][0]), ay0 = PY(line[sg - 1][1]), bx0 = PX(line[sg][0]), by0 = PY(line[sg][1]);
        if (Math.max(ax0, bx0) < -ra || Math.min(ax0, bx0) > W + ra || Math.max(ay0, by0) < -ra || Math.min(ay0, by0) > W + ra) continue;
        const parts = Math.max(1, Math.ceil(Math.max(Math.abs(bx0 - ax0), Math.abs(by0 - ay0)) / 24));   // bucati scurte: cutia din jurul fiecareia ramane mica
        const dx = (bx0 - ax0) / parts, dy = (by0 - ay0) / parts, L2 = dx * dx + dy * dy || 1e-9;
        for (let part = 0; part < parts; part++) {
          const ax = ax0 + dx * part, ay = ay0 + dy * part;
          const i0 = Math.max(0, Math.floor(Math.min(ax, ax + dx) - ra)), i1 = Math.min(W - 1, Math.ceil(Math.max(ax, ax + dx) + ra));
          const j0 = Math.max(0, Math.floor(Math.min(ay, ay + dy) - ra)), j1 = Math.min(W - 1, Math.ceil(Math.max(ay, ay + dy) + ra));
          for (let j = j0; j <= j1; j++) {
            const py = j + 0.5 - ay, row = j * W;
            for (let i = i0; i <= i1; i++) {
              const px = i + 0.5 - ax, t = clamp((px * dx + py * dy) / L2, 0, 1), ex = px - t * dx, ey = py - t * dy, d = ex * ex + ey * ey;
              if (d <= q1) { const v = d <= q2 ? v2 : v1; if (blockM[row + i] < v) blockM[row + i] = v; }
            }
          }
        }
      }
    };
    const q = layer => map.querySourceFeatures('omt', { sourceLayer: layer });
    const polysOf = (f, fn) => { const t = f.geometry.type, c = f.geometry.coordinates; if (t === 'Polygon') fn(c); else if (t === 'MultiPolygon') c.forEach(fn); };
    const linesOf = (f, fn) => { const t = f.geometry.type, c = f.geometry.coordinates; if (t === 'LineString') fn(c); else if (t === 'MultiLineString') c.forEach(fn); };
    const paint = async (features, buf, val) => {
      for (const f of features) { polysOf(f, poly => fillPoly(poly, buf, val)); if (due()) await breathe(); }
    };
    // toate datele hartii se citesc aici, inainte de prima pauza: masca vine dintr-o singura stare a hartii
    const land = q('landcover'), use = q('landuse'), water = q('water'), bldg = q('building'), roads = q('transportation');
    const grassOf = list => land.filter(f => f.properties.class === 'grass' && list.includes(f.properties.subclass));
    await paint(use.filter(f => LIVED.includes(f.properties.class)), livedM, 1);
    await paint(grassOf(['scrub', 'heath']), osmM, 1);
    await paint(grassOf(GREEN_COVER), osmM, 2);
    await paint(use.filter(f => GREEN_USE.includes(f.properties.class) && f.properties.class !== 'pitch'), osmM, 2);
    await paint(land.filter(f => f.properties.class === 'wood'), osmM, 3);
    await paint(water, blockM, 2);
    await paint(use.filter(f => f.properties.class === 'pitch'), blockM, 2);      // pe terenul de sport nu cresc copaci
    await paint(bldg, blockM, 3);
    for (const f of roads) {                     // drumul propriu-zis si, la cele late, loc pentru o coroana mare (potecile trec pe sub copaci)
      const w = ROAD_M[f.properties.class];
      if (w) linesOf(f, l => thick(l, (w + (w > 4.5 ? 9 : 2)) / 2 / res, 1, (w + (w > 4.5 ? 3 : 2)) / 2 / res, 2));
      if (due()) await breathe();
    }
    const route = getRoute() || [];
    if (route.length > 1) thick(route, T.routeClear / res, 2, T.routeClear / res, 2);
    if (due()) await breathe();
    // cat de "oras" e un loc: cat din suprafata din jur e ocupata de cladiri (grila de ~24 m, citita cu vecinii ei)
    const cs = Math.max(2, Math.round(24 / res)), gw = Math.ceil(W / cs), built = new Float32Array(gw * gw), per = 4 / (cs * cs);
    for (let py = 0; py < W; py += 2)
      for (let px = 0, row = Math.floor(py / cs) * gw, i = py * W; px < W; px += 2, i += 2) if (blockM[i] === 3) built[row + Math.floor(px / cs)] += per;
    const townAt = (px, py) => {               // 0 = camp, 1 = cartier construit (cel putin ~5% din suprafata e cladire)
      const ci = Math.floor(px / cs), cj = Math.floor(py / cs);
      let sum = 0, n = 0;
      for (let b = Math.max(0, cj - 1); b <= Math.min(gw - 1, cj + 1); b++)
        for (let a = Math.max(0, ci - 1); a <= Math.min(gw - 1, ci + 1); a++) { sum += built[b * gw + a]; n++; }
      return clamp(sum / n / 0.05, 0, 1);
    };
    const rb = Math.ceil(4 / res);
    const nearBuilding = (px, py) => {         // o cladire la mai putin de ~4 m: coroana ar intra in perete
      for (let b = Math.max(0, py - rb); b <= Math.min(W - 1, py + rb); b++)
        for (let a = Math.max(0, px - rb); a <= Math.min(W - 1, px + rb); a++) if (blockM[b * W + a] === 3) return true;
      return false;
    };

    // --- imaginile din satelit si relieful pentru zona, ca numere
    const sat = new Map(), jobs = [];
    if (satPixels) {
      const n = 1 << zs;
      for (let x = Math.floor(mercX((cx - R) / kx) * n); x <= Math.floor(mercX((cx + R) / kx) * n); x++)
        for (let y = Math.floor(mercY((cy + R) / ky) * n); y <= Math.floor(mercY((cy - R) / ky) * n); y++)
          jobs.push(satPixels(zs + '/' + x + '/' + y).then(t => { if (t) sat.set(x + '/' + y, t); }));
    }
    const ne = 1 << ze, far = 1200;             // relieful: si in jurul zonei, pentru umbrele aruncate de munti
    const ex0 = Math.floor(mercX((cx - R - far) / kx) * ne), ex1 = Math.floor(mercX((cx + R + far) / kx) * ne);
    const ey0 = Math.floor(mercY((cy + R + far) / ky) * ne), ey1 = Math.floor(mercY((cy - R - far) / ky) * ne), ew = ex1 - ex0 + 1;
    const demJobs = [];
    for (let y = ey0; y <= ey1; y++) for (let x = ex0; x <= ex1; x++) demJobs.push(dem ? dem(ze, x, y) : null);
    work += performance.now() - slice;
    const [dt] = await Promise.all([Promise.all(demJobs), Promise.all(jobs)]);
    if (my !== seq) return;                    // intre timp harta s-a mutat: lasam actualizarea mai noua
    slice = performance.now();

    const ns = 1 << zs;
    const satAt = (x, y) => {                  // [vegetatie, padure] sau null daca nu avem imagine acolo
      const fx = mercX(x / kx) * ns, fy = mercY(y / ky) * ns;
      const t = sat.get(Math.floor(fx) + '/' + Math.floor(fy));
      if (!t) return null;
      const px = Math.min(t.w - 1, Math.floor((fx - Math.floor(fx)) * t.w)), py = Math.min(t.h - 1, Math.floor((fy - Math.floor(fy)) * t.h));
      const i = 4 * (py * t.w + px);
      return vegIndex(t.d[i], t.d[i + 1], t.d[i + 2]);
    };
    const demPx = (n, i, j) => {               // un pixel de relief, dupa pozitia lui in toata lumea
      const tx = Math.floor(i / n), ty = Math.floor(j / n);
      if (tx < ex0 || tx > ex1 || ty < ey0 || ty > ey1) return NaN;
      const t = dt[(ty - ey0) * ew + (tx - ex0)];
      return t && t.n === n ? t.h[(j - ty * n) * n + (i - tx * n)] : NaN;
    };
    const n0 = (dt.find(t => t) || { n: 256 }).n;
    // altitudinea reala (metri), interpolata la fel ca in MapLibre (pixelul i sta la i/n), ca sa cada copacul exact
    // pe relieful desenat; NaN daca nu avem date
    const elevAt = (x, y) => {
      const gx = mercX(x / kx) * ne * n0, gy = mercY(y / ky) * ne * n0, i = Math.floor(gx), j = Math.floor(gy), u = gx - i, v = gy - j;
      const a = demPx(n0, i, j), b = demPx(n0, i + 1, j), c2 = demPx(n0, i, j + 1), d = demPx(n0, i + 1, j + 1);
      if (a !== a || b !== b || c2 !== c2 || d !== d) return a === a ? a : b === b ? b : c2 === c2 ? c2 : d;
      return (a * (1 - u) + b * u) * (1 - v) + (c2 * (1 - u) + d * u) * v;
    };
    const sunAt = (x, y, h0) => {              // cat soare ajunge la copac: mergem spre soare si vedem daca relieful il acopera
      let sh = 1;
      for (let i = 0; i < 7; i++) {
        const t = 18 * Math.pow(1600 / 18, (i + 0.5) / 7), h = elevAt(x - sx * t, y - sy * t);
        if (h === h) sh = Math.min(sh, 5 * (h0 + t * tanA - h) / t + 0.2);
      }
      sh = clamp(sh, 0, 1);
      return sh * sh * (3 - 2 * sh);
    };

    let pts = [];
    for (let gi = Math.floor((cx - R) / S); gi <= Math.ceil((cx + R) / S); gi++) {
      for (let gj = Math.floor((cy - R) / S); gj <= Math.ceil((cy + R) / S); gj++) {
        // un loc in celula; daca pica pe o cladire sau pe drum, inca doua incercari (in oras, printre case, conteaza)
        let x = 0, y = 0, mpx = 0, mpy = 0, mi = 0, blk = 3, tw = 0;
        for (let k = 0; k < 3 && blk > 1; k++) {
          x = (gi + 0.5 + (ihash(gi, gj, 1 + 20 * k) - 0.5) * 0.9) * S; y = (gj + 0.5 + (ihash(gi, gj, 2 + 20 * k) - 0.5) * 0.9) * S;
          mpx = clamp(Math.floor((x - x0) / res), 0, W - 1); mpy = clamp(Math.floor((y1 - y) / res), 0, W - 1);
          mi = mpy * W + mpx; blk = blockM[mi]; tw = townAt(mpx, mpy);
          if (blk < 2 && tw > 0 && nearBuilding(mpx, mpy)) blk = 3;
        }
        if (blk > 1) continue;
        const d2 = ((x - cx) * (x - cx) + (y - cy) * (y - cy)) / (R * R);
        if (d2 > 1 || ihash(gi, gj, 9) < sstep(0.6, 1, d2)) continue;         // spre margine se raresc, nu se taie brusc
        const soft = blk === 1;                  // la marginea drumului: loc doar pentru copacii mici de oras
        const oc = soft ? 0 : osmM[mi], osm = oc === 3 ? 1 : oc ? 0.3 : 0, v = satAt(x, y), pick = ihash(gi, gj, 3);
        let forest = soft ? 0 : v ? Math.max(v[1], osm * 0.45) : osm, town = 0;
        if (oc === 2) { forest = Math.max(forest, v ? 0.22 + 0.5 * v[0] : 0.45); town = 1; }   // parc, gradina publica, cimitir
        else if (!oc && townK) {                 // prin cartiere: copaci in curti si intre blocuri, mai ales unde satelitul vede verde
          const lived = Math.max(livedM[mi] ? 0.6 : 0, tw);
          const p = townK * lived * (v ? 0.18 + 0.82 * sstep(0, 0.12, v[2]) : 0.4);
          if (p > forest) { forest = p; town = 2; }
        }
        let kind = -1;
        if (pick < forest * T.density) kind = 1;                 // copac; brad sau foios se hotaraste mai jos, dupa altitudine
        else if (!soft && v && pick > 1 - T.bushes * v[0]) kind = 2;      // tufe razlete pe pajisti
        if (kind < 0 || (soft && town !== 2)) continue;
        pts.push({ x, y, kind, gi, gj, keep: ihash(gi, gj, 7), town });
      }
      if (due()) await breathe();
    }
    if (pts.length > T.max) { const keep = T.max / pts.length; pts = pts.filter(t => t.keep < keep); }   // rarim uniform, nu taiem o zona

    // --- fiecare copac: marime, culoare, altitudinea solului de sub el si cat soare primeste
    const lat0 = cy / ky, X0 = mercX(cx / kx), Y0 = mercY(lat0), S0 = EARTH * Math.cos(lat0 * RAD), ex = cfg.dem.exaggeration || 1;
    const out = [[], []], placed = [];
    let cnt = 0;
    for (const t of pts) {
      if ((++cnt & 63) === 0 && due()) await breathe();
      const h = elevAt(t.x, t.y);
      if (h !== h) continue;                   // fara relief sub el, copacul ar pluti: il lasam deoparte
      const gx = elevAt(t.x + 15, t.y) - elevAt(t.x - 15, t.y), gy = elevAt(t.x, t.y + 15) - elevAt(t.x, t.y - 15);
      if (Math.hypot(gx, gy) / 30 > 0.78 + 0.25 * t.keep) continue;            // nici copaci pe pereti abrupti (ca in shaderul de sol)
      // brazii: cati spune T.conifers la munte (de la ~700 m in sus), tot mai putini spre ses; pe palcuri, nu unul cate unul
      if (t.kind === 1 && 0.6 * ihash(t.gi, t.gj, 6) + 0.4 * ihash(t.gi >> 2, t.gj >> 2, 8) < T.conifers * clamp((h - 250) / 450, 0.2, 1.3) * (t.town ? 0.5 : 1)) t.kind = 0;
      const s = ihash(t.gi, t.gj, 5), r = ihash(t.gi, t.gj, 4), pal = t.town && t.kind ? TOWN_PAL : PAL[t.kind], col = pal[Math.floor(r * pal.length) % pal.length];
      const tone = 0.90 + 0.20 * ihash(t.gi, t.gj, 10), k = T.scale * (t.town === 2 ? 0.62 : 1);   // copacii din curti sunt mai mici
      if (t.kind === 0) { t.H = (19 + 14 * s) * k; t.R = (5.0 + 2.6 * s) * k; }
      else if (t.kind === 1) { t.H = (12 + 8 * s) * k; t.R = (6.4 + 3.2 * s) * k; }
      else { t.H = (3.4 + 2.4 * s) * k; t.R = (3.2 + 2.2 * s) * k; }
      out[t.kind === 0 ? 0 : 1].push((mercX(t.x / kx) - X0) * S0, (mercY(t.y / ky) - Y0) * S0, h * ex, r * 6.283,
        t.R, t.H, sunAt(t.x, t.y, h), 0, col[0] * tone, col[1] * tone, col[2] * tone);
      placed.push(t);
    }
    const feats = [];
    for (let i = 0; i < placed.length; i += 512) { shadows(feats, placed, i, Math.min(placed.length, i + 512)); if (due()) await breathe(); }
    // ---- copacii si umbrele lor se schimba impreuna, intr-un singur pas
    src.setData({ type: 'FeatureCollection', features: feats });
    sets[0].data = new Float32Array(out[0]); sets[1].data = new Float32Array(out[1]);
    anchor = [X0, Y0, S0]; dirty = true;
    work += performance.now() - slice;
    // ms = cat a lucrat pagina, adunat din felii; wall = cat a durat cu tot cu pauze
    fx.treeCount = placed.length; fx.zone = { R: Math.round(R), dist: Math.round(dist), ms: Math.round(work), wall: Math.round(performance.now() - t0) };
    map.triggerRepaint();
  }
  const safe = () => { update().catch(e => { if (e !== STALE) console.warn('copacii nu s-au putut actualiza:', e); }); };
  const fx = { treeCount: 0, zone: null, setEnabled(on) { enabled = on; if (on) safe(); else map.triggerRepaint(); }, refresh() { key = ''; safe(); } };
  map.on('idle', safe);
  return fx;
}

// ====================================================================================================
// 5. Shaderul final, pe tot cadrul
// ====================================================================================================
const VS_POST = `#version 300 es
in vec2 a; out vec2 vUv;
void main(){ vUv=a*0.5+0.5; gl_Position=vec4(a,0.,1.); }`;
const FS_POST = `#version 300 es
precision highp float;
uniform sampler2D uTex; uniform vec2 uPx; uniform vec4 uK;   // claritate, contrast, saturatie, vigneta
in vec2 vUv; out vec4 o;
void main(){
  vec3 c=texture(uTex,vUv).rgb;
  vec3 b=(texture(uTex,vUv+vec2(uPx.x,0.)).rgb+texture(uTex,vUv-vec2(uPx.x,0.)).rgb
         +texture(uTex,vUv+vec2(0.,uPx.y)).rgb+texture(uTex,vUv-vec2(0.,uPx.y)).rgb)*0.25;
  c=clamp(c+(c-b)*uK.x,0.0,1.0);                              // claritate (masca de neclaritate)
  float l=dot(c,vec3(0.2126,0.7152,0.0722));
  c=mix(vec3(l),c,uK.z);                                      // saturatie
  c=mix(c,c*c*(3.0-2.0*c),uK.y);                              // contrast (curba in S)
  c*=mix(vec3(0.96,0.99,1.05),vec3(1.03,1.00,0.96),smoothstep(0.05,0.85,l));   // umbre reci, lumini calde
  vec2 q=(vUv-0.5)*vec2(1.0,0.86);
  c*=1.0-uK.w*smoothstep(0.38,0.86,length(q));                // vigneta
  o=vec4(clamp(c,0.0,1.0),1.0);
}`;

function makePost(cfg) {
  let prog = null, vao = null, tex = null, tw = 0, th = 0, U = null, frames = 0;
  return {
    id: 'fx-post', type: 'custom', renderingMode: '2d', enabled: false, failed: false,
    init(gl) {                                 // la primul cadru: dupa render() harta isi reface singura starea GL
      try {
        if (typeof WebGL2RenderingContext === 'undefined' || !(gl instanceof WebGL2RenderingContext)) throw new Error('fara WebGL2');
        prog = program(gl, VS_POST, FS_POST); vao = triangle(gl); tex = gl.createTexture();
        U = { tex: gl.getUniformLocation(prog, 'uTex'), px: gl.getUniformLocation(prog, 'uPx'), k: gl.getUniformLocation(prog, 'uK') };
        gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, tex);
        for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, p, gl.LINEAR);
        for (const p of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, p, gl.CLAMP_TO_EDGE);
      } catch (e) { this.failed = true; console.warn('shaderul final nu porneste:', e); }
    },
    render(gl) {
      if (!this.enabled || this.failed) return;
      if (!prog) { this.init(gl); if (this.failed) return; }
      const w = gl.drawingBufferWidth, h = gl.drawingBufferHeight, P = cfg.fx.post;
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, tex);
      if (w !== tw || h !== th) { gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null); tw = w; th = h; }
      gl.copyTexSubImage2D(gl.TEXTURE_2D, 0, 0, 0, 0, 0, w, h);          // cadrul desenat pana acum
      gl.disable(gl.DEPTH_TEST); gl.disable(gl.STENCIL_TEST); gl.disable(gl.BLEND); gl.disable(gl.CULL_FACE); gl.disable(gl.SCISSOR_TEST);
      gl.colorMask(true, true, true, true); gl.viewport(0, 0, w, h);
      gl.useProgram(prog); gl.bindVertexArray(vao);
      gl.uniform1i(U.tex, 0); gl.uniform2f(U.px, 1 / w, 1 / h); gl.uniform4f(U.k, P.sharpen, P.contrast, P.saturation, P.vignette);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.bindVertexArray(null);
      if (frames++ < 3 && gl.getError() !== gl.NO_ERROR) { this.failed = true; console.warn('shaderul final a fost oprit (eroare WebGL)'); }
    }
  };
}

// ====================================================================================================
// Legarea de harta
// ====================================================================================================
if (IN_WORKER) {
  // Acelasi fisier, incarcat ca worker: primeste cereri de tigle de sol, le deseneaza si trimite inapoi imaginile.
  // Deseneaza doar cat are "credit" (cel mult 3 imagini pe care harta nu le-a luat inca): asa nu tine placa video
  // ocupata cu tigle pe care harta oricum le primeste una pe cadru.
  let ground = null, credits = 3, busy = false;
  const jobs = new Map(), ready = [];
  const text = e => String((e && e.message) || e);
  const pump = async () => {                   // cate una, in ordinea in care le-au sosit datele
    if (busy) return;
    busy = true;
    while (credits > 0 && ready.length) {
      const j = ready.shift();
      if (!jobs.delete(j.id)) continue;         // anulata intre timp
      credits--;
      try {
        const bmp = await ground.draw(j.style, j.z, j.x, j.y, j.data);
        self.postMessage({ t: 'tile', id: j.id, bmp }, [bmp]);
      } catch (e) { credits++; self.postMessage({ t: ground.isLost() ? 'dead' : 'tile', id: j.id, err: text(e) }); }
    }
    busy = false;
  };
  self.onmessage = e => {
    const m = e.data;
    if (m.t === 'init') {
      try { ground = makeGround(m.cfg, makeDem(m.cfg.dem), makeSat(m.cfg).sat, m.N); self.postMessage({ t: 'ready', ok: !!ground }); }
      catch (err) { ground = null; self.postMessage({ t: 'ready', ok: false, err: text(err) }); }
    } else if (m.t === 'tile' && ground) {
      jobs.set(m.id, m);
      ground.load(m.z, m.x, m.y).then(data => { if (jobs.has(m.id)) { m.data = data; ready.push(m); pump(); } },
        err => { if (jobs.delete(m.id)) self.postMessage({ t: 'tile', id: m.id, err: text(err) }); });
    } else if (m.t === 'abort') jobs.delete(m.id);
    else if (m.t === 'more') { credits++; pump(); }
  };
  return;
}

let protocolFor = null;                       // protocolul de tigle e global; il legam de harta curenta

window.MapFX = {
  attach(map, cfg, opt) {
    const ids = [], fx = { ground: false, vector: false, mode: 'osm', trees: null, post: null };
    const vis = (id, on) => { if (map.getLayer(id)) map.setLayoutProperty(id, 'visibility', on ? 'visible' : 'none'); };
    let ground = null;
    const dem = makeDem(cfg.dem), sats = makeSat(cfg);

    try {                                       // 1. solul
      ground = groundService(map, cfg, dem, sats.sat, cfg.fx.tilePx || (window.devicePixelRatio > 1.4 ? 1024 : 512));
      if (ground) {
        if (!protocolFor) maplibregl.addProtocol('fxground', (params, abort) => protocolFor(params, abort));
        protocolFor = async (params, abort) => {
          const m = /^fxground:\/\/(\w+)\/(\d+)\/(\d+)\/(\d+)/.exec(params.url);
          return { data: await ground.render(m[1], +m[2], +m[3], +m[4], abort && abort.signal) };
        };
        // solul e facut din relief si din imaginile din satelit: pastram atribuirea amandurora
        const attribution = [cfg.dem.attribution, cfg.sat && cfg.sat.tiles ? cfg.sat.attribution : ''].filter(Boolean).join(' | ');
        for (const style of ['teren', 'sat']) {
          map.addSource('fx-ground-' + style, { type: 'raster', tiles: ['fxground://' + style + '/{z}/{x}/{y}'], tileSize: 512, minzoom: 6,
            maxzoom: Math.min(cfg.dem.maxzoom, 15), attribution });
          map.addLayer({ id: 'fx-ground-' + style, type: 'raster', source: 'fx-ground-' + style, layout: { visibility: 'none' },
            paint: { 'raster-fade-duration': 0 } }, 'a-ground');
        }
        fx.ground = true; fx.stats = ground.stats;
      }
    } catch (e) { console.warn('solul cu shader nu porneste:', e); }

    if (cfg.vector && cfg.vector.url) {         // 2-3. detalii vectoriale si copaci
      try {
        addVector(map, cfg, ids);
        fx.trees = makeTrees(map, cfg, opt.route, ids, ground && sats.satPixels, dem);
        fx.vector = true;
      } catch (e) { console.warn('detaliile vectoriale nu pornesc:', e); }
    }
    if (cfg.fx.post && cfg.fx.post.enabled) {   // 4. shaderul final: sub nume, ca textul sa ramana curat
      try { fx.post = makePost(cfg); map.addLayer(fx.post); } catch (e) { fx.post = null; }
    }
    if (fx.vector) { try { addLabels(map, cfg, ids); } catch (e) { console.warn('numele de locuri nu pornesc:', e); } }
    try { map.setLight({ anchor: 'map', position: [1.5, cfg.fx.sunAz, 90 - cfg.fx.sunAlt], color: '#ffffff', intensity: 0.62 }); } catch (e) { /* optional */ }

    fx.setMode = m => {
      fx.mode = m;
      const on = m !== 'osm';
      vis('fx-ground-teren', on && fx.ground && m !== 'sat');
      vis('fx-ground-sat', fx.ground && m === 'sat');
      for (const id of ids) vis(id, on);
      if (on && fx.vector) for (const id in TINT) if (map.getLayer(id)) map.setPaintProperty(id, 'fill-opacity', TINT[id][m === 'sat' ? 1 : 0]);
      if (fx.trees) fx.trees.setEnabled(on);
      if (fx.post) fx.post.enabled = on;
      map.triggerRepaint();
    };
    return fx;
  }
};
})();
