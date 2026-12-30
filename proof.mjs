// SPDX-License-Identifier: Apache-2.0
// Only the public playbook is staged for the builder. No document reaches a tool.
import { spawn, spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { createInterface } from 'node:readline';
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, statSync,
  writeFileSync } from 'node:fs';
import { basename, dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { strict as assert } from 'node:assert';

const here = dirname(fileURLToPath(import.meta.url));
const base = process.cwd();
const file = (path) => readFileSync(path, 'utf8');
const json = (path) => JSON.parse(file(path));
const hash = (data) => createHash('sha256').update(data).digest('hex');
const write = (path, data) => writeFileSync(path,
  typeof data === 'string' || Buffer.isBuffer(data) ? data : JSON.stringify(data, null, 2) + '\n',
  { flag: 'wx', mode: 0o600 });
const tool = name => {
  const leaf = name === 'cli' ? 'knolo.mjs' : 'knolo-' + name + '.mjs';
  for (const root of [here, base]) {
    const dir = join(root, 'node_modules', '@knolo', name);
    if (existsSync(join(dir, 'bin', leaf))) {
      const v = json(join(here, 'package.json')).dependencies['@knolo/' + name];
      assert.equal(json(join(dir,'package.json')).version, v, 'Install the pinned packages');
      return join(dir, 'bin', leaf);
    }
  }
  throw Error('Missing @knolo/' + name + '. Run pnpm install --ignore-scripts --frozen-lockfile');
};
const cli = tool('cli'), mcp = tool('mcp'), box = tool('box');
const root = mkdtempSync(join(base, '.witness-'));
const loc = (...parts) => join(root, ...parts);
const agentId = 'chart-witness', sessionId = 'public-example';
const env = { HOME: root, USERPROFILE: root, GROK_HOME: root, KNOLO_HOME: root,
  TEMP: root, TMP: root, TMPDIR: root, XDG_CONFIG_HOME: root, LANG: 'C.UTF-8', NO_COLOR: '1' };
for (const key of ['SystemRoot', 'WINDIR', 'SystemDrive']) {
  if (process.env[key]) env[key] = process.env[key];
}
const options = { env, cwd: root, windowsHide: true };
function exec(bin, args) {
  const child = spawnSync(process.execPath, [bin, ...args],
    { ...options, timeout: 30000, encoding: 'utf8', maxBuffer: 4 * 1024 * 1024 });
  if (child.error) throw child.error;
  if (child.status !== 0) throw Error(basename(bin) + ' ' + args[0] + ' failed. ' +
    (child.stderr || child.stdout || '').slice(0, 1400));
  return JSON.parse(child.stdout);
}
const imageName = 'chart-witness.v5';
const playbook = file(join(here, 'playbook.md')).replace(/\r\n/g, '\n');
const headings = Array.from(playbook.matchAll(/^# ([A-Z]+) \| (.+)$/gm));
const routes = new Map(headings.map(m => [m[1], m[2]]));
assert.equal(routes.size, 11);
function build() {
  const docs = loc('cards');
  mkdirSync(docs);
  write(join(docs, 'playbook.md'), playbook);
  const config = loc('build.json');
  const output = loc('built');
  write(config, {
    grokHome: root, output, agentId, sessionId, agents: [agentId], autoRebuild: false,
    scopes: { files: { roots: [docs] }, skills: { roots: [] },
      memory: { roots: [] }, transcripts: { roots: [] } }
  });
  exec(box, ['build', '--config', config]);
  const dest = loc('export');
  const result = exec(box, ['export', '--config', config, '--out', dest,
    '--license', 'Apache-2.0', '--scope', 'files']);
  assert.equal(result.ok, true);
  assert.deepEqual(result.findings, []);
  assert.deepEqual(result.overrides, []);
  assert.equal(result.images.length, 1);
  assert.equal(result.images[0].chunks, routes.size);
  const pins = json(join(output, 'pins.json')).scopes;
  assert.deepEqual(Object.keys(pins), ['files']);
  const { sha256, stateRoot } = pins.files;
  const bytes = readFileSync(join(dest, 'files.v5'));
  assert.equal(hash(bytes), sha256);
  assert(!bytes.includes(Buffer.from(root)));
  assert(!bytes.includes(Buffer.from(root.replaceAll('\\', '/'))));
  const release = loc('release');
  mkdirSync(release);
  write(join(release, imageName), bytes);
  write(join(release, 'pin.json'), {
    file: imageName, sha256, stateRoot, playbookSha256: hash(playbook), license: 'Apache-2.0'
  });
  copyFileSync(join(output, 'policy.json'), join(release, 'policy.json'));
  return release;
}

function mount(dir) {
  const p = json(join(dir, 'pin.json'));
  const pack = join(dir, imageName);
  const config = loc('reader.json');
  assert.equal(p.playbookSha256, hash(playbook));
  assert.equal(p.file, imageName);
  assert.equal(p.sha256, hash(readFileSync(pack)));
  assert.equal(p.license, 'Apache-2.0');
  const auditDir = loc('audit');
  mkdirSync(auditDir);
  write(config, { agentId, sessionId, auditDir, grokHome: root, mounts: [{
    id: 'files', path: pack, sha256: p.sha256, stateRoot: p.stateRoot,
    policyPath: join(dir, 'policy.json'), agents: [agentId], principal: 'box:reader'
  }] });
  return { p, pack, config };
}

// Deliberately small MCP client. One request outstanding, JSON lines over stdio.
async function queryCards(config, codes) {
  const child = spawn(process.execPath, [mcp, '--config', config],
    { ...options, stdio: ['pipe', 'pipe', 'pipe'] });
  let err = '', seq = 0;
  child.stderr.setEncoding('utf8').on('data', chunk => { err = (err + chunk).slice(-500); });
  const lines = createInterface({ input: child.stdout, crlfDelay: Infinity });
  const input = lines[Symbol.asyncIterator]();
  const writeMessage = msg => child.stdin.write(JSON.stringify({ jsonrpc: '2.0', ...msg }) + '\n');
  const timer = setTimeout(() => child.kill(), 30000);
  async function call(method, params) {
    const id = ++seq;
    writeMessage({ id, method, params });
    while (true) {
      const {done, value} = await input.next();
      if (done) throw Error('MCP stopped or timed out. ' + err);
      const reply = JSON.parse(value);
      if (reply.id === undefined) continue;
      assert.equal(reply.id, id);
      if (reply.error) throw Error(JSON.stringify(reply.error));
      if (reply.result.isError) throw Error(reply.result.content[0].text);
      return reply.result;
    }
  }
  try {
    const hello = await call('initialize', { protocolVersion: '2025-11-25',
      capabilities: {}, clientInfo: { name: agentId, version: '1.0.0' } });
    assert(hello.capabilities.tools);
    writeMessage({ method: 'notifications/initialized' });
    const list = await call('tools/list', {});
    assert(list.tools.some(t => t.name === 'knolo_search'));
    const evidence = new Map();
    for (const code of codes) {
      const query = routes.get(code);
      assert(query);
      const search = await call('tools/call', { name: 'knolo_search',
        arguments: { query, imageIds: ['files'], limit: 1 } });
      const result = search.structuredContent || JSON.parse(search.content[0].text);
      assert.equal(result.hits.length, 1, code + ' missing');
      const hit = result.hits[0];
      assert.equal(hit.imageId, 'files');
      assert.equal(hit.match, 'all');
      assert.equal(hit.receiptId, result.receipts[0].receiptId);
      const read = await call('tools/call', { name: 'knolo_get',
        arguments: { imageId: 'files', objectId: hit.objectId, stateRoot: hit.stateRoot } });
      const chunk = read.structuredContent || JSON.parse(read.content[0].text);
      evidence.set(code, {hit, chunk});
    }
    return evidence;
  } finally {
    clearTimeout(timer);
    lines.close();
    child.stdin.end();
    child.kill();
  }
}

// Verify the exact card text, not merely that some receipt verifies.
function checkCard(code, {hit, chunk}, pin) {
  assert.equal(hit.stateRoot, pin.stateRoot);
  assert.equal(chunk.stateRoot, hit.stateRoot);
  assert.equal(chunk.objectId, hit.objectId);
  const index = headings.findIndex(m => m[1] === code);
  const section = playbook.slice(headings[index].index, headings[index + 1]?.index).trim();
  const [source, lines, blank, ...body] = chunk.content.split('\n');
  assert.equal(source, 'source: cards/playbook.md');
  const start = playbook.slice(0, headings[index].index).split('\n').length;
  assert.equal(lines, 'locator: lines ' + start + '-' +
    (headings[index + 1] ? playbook.slice(0, headings[index + 1].index).split('\n').length - 1
      : playbook.split('\n').length));
  assert.equal(blank, '');
  assert.equal(body.join('\n'), section, 'Wrong decision card for ' + code);
  return { code, query: routes.get(code), objectId: hit.objectId, source: source.slice(8),
    lines: lines.slice(9), text: section };
}

function verifyBundle(path, card, pin, pack) {
  const verify = exec(cli, ['receipt', 'verify', path, '--pack', pack]);
  assert.equal(verify.ok, true);
  assert.equal(verify.decision, 'allow');
  assert.equal(verify.redactedCaller, true);
  assert.equal(verify.integrity, 'record-and-replay');
  assert.equal(verify.byteSha256, pin.sha256);
  assert.equal(verify.stateRoot, pin.stateRoot);
  const { receipt } = json(path);
  assert.equal(receipt.receiptId, verify.receiptId);
  assert.equal(receipt.query, card.query);
  assert.equal(receipt.queryResult.hits.length, 1);
  assert.equal(receipt.queryResult.hits[0].objectId, card.objectId);
  const cite = exec(cli, ['receipt', 'cite', path, '--pack', pack]);
  assert.equal(cite.version, 'knolo-verified-answer-v1');
  assert.equal(cite.pack.stateRoot, pin.stateRoot);
  assert.equal(cite.pack.byteSha256, pin.sha256);
  return {verify, cite};
}

// Never forward strings from a deck or report. Select fixed queries by code only.
function reportPlan(path) {
  assert(statSync(path).size <= 96 * 1024 * 1024, 'Report size limit');
  const r = json(path);
  assert.equal(r.schema, 'chart-witness/1');
  assert(Array.isArray(r.records) && r.records.length > 0 && r.records.length <= 30001);
  const groups = new Map();
  r.records.forEach(({code}, index) => {
    assert(routes.has(code), 'Unsupported record code');
    if (!groups.has(code)) groups.set(code, []);
    groups.get(code).push(index);
  });
  return groups;
}
const argv = process.argv.slice(2);
const action = argv[0] ?? '--verify';
const fromReport = action === '--report';
assert((fromReport && argv.length === 2) ||
  (['--verify', '--build'].includes(action) && argv.length <= 1),
  'Run node proof.mjs [--build | --verify | --report local.json]');
const rebuilding = action === '--build';
const plan = fromReport ? reportPlan(resolve(argv[1])) : null;
const dir = rebuilding ? build() : here;
const {p, pack, config} = mount(dir);
const codes = plan ? [...plan.keys()] : [...routes.keys()];
const evidence = await queryCards(config, codes);
const answers = codes.map(code => checkCard(code, evidence.get(code), p));
if (!fromReport) {
  assert.throws(() => checkCard('LABEL', evidence.get('NUMBER'), p), assert.AssertionError);
  assert.equal(new Set(answers.map(a => a.objectId)).size, routes.size);
  console.log('Exact decision cards ' + answers.length + '/' + routes.size + '. Wrong card rejected.');
}
if (!rebuilding && !fromReport) {
  const numeric = answers.find(answer => answer.code === 'NUMBER');
  const original = verifyBundle(join(here, 'number.receipt.json'), numeric, p, pack);
  assert.deepEqual(original, json(join(here, 'verification.json')));
  console.log('Published receipt replays and matches the recorded citation.');
}
for (const card of answers) {
  if (!fromReport && card.code !== 'NUMBER') continue;
  const id = evidence.get(card.code).hit.receiptId;
  const output = join(rebuilding ? dir : root, card.code.toLowerCase() + '.receipt.json');
  const exported = exec(cli, ['receipt', 'export', id, '--config', config,
    '--out', output, '--redact']);
  assert.equal(exported.ok, true);
  const checked = verifyBundle(output, card, p, pack);
  assert.equal(checked.verify.receiptId, id);
  if (rebuilding) write(join(dir, 'verification.json'), checked);
  if (fromReport) {
    card.recordIndexes = plan.get(card.code);
    card.receipt = basename(output);
    card.proof = checked;
  }
  console.log(card.code + ' verified ' + id + '  ' + card.lines);
}
if (fromReport) write(loc('guidance.json'), { schema: 'chart-witness-guidance/1', pin: p, answers });
console.log('SHA256 ' + p.sha256 + '\nState root ' + p.stateRoot);
console.log(rebuilding ? 'New distribution files in ' + dir : 'Local audit files in ' + root);
