// Codul QR cu care aplicatia se deschide in Expo Go FARA butonul lui albastru cu roata dintata (meniul de
// dezvoltare al Expo Go). Se ruleaza in alt terminal, cat merge `npx expo start`:
//
//   npm run qr                    adresa Mac-ului din reteaua locala, portul 8081
//   npm run qr -- 8082            alt port (daca Expo a pornit pe altul)
//   npm run qr -- 192.168.1.20    alta adresa (daca Mac-ul are mai multe retele)
//
// Pe iPad: Camera -> codul de mai jos -> se deschide Expo Go.

const net = require('net');
const os = require('os');
const path = require('path');

function lanAddress() {
  if (process.env.REACT_NATIVE_PACKAGER_HOSTNAME) return process.env.REACT_NATIVE_PACKAGER_HOSTNAME; // aceeasi variabila ca Expo
  const all = Object.entries(os.networkInterfaces()).flatMap(([name, list]) =>
    (list || []).filter((a) => a.family === 'IPv4' && !a.internal).map((a) => ({ name, address: a.address }))
  );
  // intai Wi-Fi-ul Mac-ului (en0), apoi orice alta interfata
  return (all.find((a) => a.name === 'en0') || all[0] || {}).address || null;
}

// toqr vine odata cu Expo: cu el isi deseneaza si Expo propriul cod QR.
function encoder() {
  try {
    return require('toqr').toQR;
  } catch {}
  try {
    const cli = path.dirname(require.resolve('@expo/cli/package.json', { paths: [path.dirname(require.resolve('expo/package.json'))] }));
    return require(require.resolve('toqr', { paths: [cli] })).toQR;
  } catch {
    return null;
  }
}

// Doua randuri de patrate pe o linie de text (jumatati de bloc). 1 = patrat inchis; marginea de 2 e deschisa.
function draw(data) {
  const n = Math.sqrt(data.length) | 0;
  const dark = (r, c) => r >= 0 && c >= 0 && r < n && c < n && !!data[r * n + c];
  const lines = [];
  for (let r = -2; r < n + 2; r += 2) {
    let line = '';
    for (let c = -2; c < n + 2; c++) {
      const top = dark(r, c);
      const bottom = dark(r + 1, c);
      line += top ? (bottom ? ' ' : '▄') : bottom ? '▀' : '█';
    }
    lines.push(line);
  }
  return lines.join('\n');
}

function listening(port) {
  return new Promise((resolve) => {
    const s = net.connect({ host: '127.0.0.1', port });
    const done = (ok) => {
      s.destroy();
      resolve(ok);
    };
    s.setTimeout(500, () => done(false));
    s.once('connect', () => done(true));
    s.once('error', () => done(false));
  });
}

async function main() {
  const args = process.argv.slice(2);
  const port = Number(args.find((a) => /^\d+$/.test(a))) || 8081;
  const host = args.find((a) => !/^\d+$/.test(a)) || lanAddress();
  if (!host) {
    console.error('Nu am gasit adresa Mac-ului in reteaua locala. Dati-o de mana: npm run qr -- 192.168.1.20');
    process.exit(1);
  }
  const url = 'exp://' + host + ':' + port + '?__expo_disable_fab=1';

  console.log('\nExpo Go, fara butonul cu roata dintata:\n\n  ' + url + '\n');
  const toQR = encoder();
  if (toQR) console.log(draw(toQR(url)) + '\n');
  else console.log('(Nu am gasit biblioteca de coduri QR a lui Expo: rulati intai `npm install`. Adresa de mai sus se poate scrie si in Safari, pe iPad.)\n');
  console.log('Pe iPad: Camera -> codul de mai sus. iPad-ul si Mac-ul stau pe aceeasi retea Wi-Fi.');
  if (!(await listening(port))) console.log('Atentie: pe portul ' + port + ' nu raspunde nimic. Porniti intai `npx expo start` (in alt terminal).');
}

main();
