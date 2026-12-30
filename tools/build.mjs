// Assemble index.html from src/app.html and the piece data.
//   node tools/build.mjs
// Pieces in pieces/data/ are embedded openly. Pieces in pieces/private/ are
// purchased scores: they are encrypted with the passphrase in .passphrase.
import { readFileSync, writeFileSync, readdirSync, existsSync } from 'node:fs';
import { gzipSync } from 'node:zlib';
import { randomBytes, pbkdf2Sync, createCipheriv } from 'node:crypto';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('..', import.meta.url));
const list = dir => existsSync(root + dir) ? readdirSync(root + dir).filter(f => f.endsWith('.json')).sort() : [];
const attr = s => s.replace(/&/g, '&amp;').replace(/"/g, '&quot;');

function embed(path, locked) {
  const json = readFileSync(path);
  const piece = JSON.parse(json);
  let data = gzipSync(json, { level: 9 });
  if (locked) {
    const pass = readFileSync(root + '.passphrase', 'utf8').trim();
    const salt = randomBytes(16), iv = randomBytes(12);
    const c = createCipheriv('aes-256-gcm', pbkdf2Sync(pass, salt, 600000, 32, 'sha256'), iv);
    data = Buffer.concat([salt, iv, c.update(data), c.final(), c.getAuthTag()]);
  }
  return `<script type="application/x-piece" data-id="${attr(piece.id)}" data-title="${attr(piece.title)}"`
    + `${locked ? ' data-locked="1"' : ''}>${data.toString('base64')}</script>`;
}

const tags = [
  ...list('pieces/data').map(f => embed(root + 'pieces/data/' + f, false)),
  ...list('pieces/private').map(f => embed(root + 'pieces/private/' + f, true)),
];
const html = readFileSync(root + 'src/app.html', 'utf8').replace('<!--PIECES-->', () => tags.join('\n'));
writeFileSync(root + 'index.html', html);
console.log(`index.html: ${(html.length / 1024) | 0} KB, ${tags.length} pieces`);
