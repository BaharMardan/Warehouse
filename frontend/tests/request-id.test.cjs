const { test } = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const vm = require('node:vm')
const path = require('node:path')
const ts = require('typescript')
const { webcrypto } = require('node:crypto')

function load(crypto) {
  const source = fs.readFileSync(path.join(__dirname, '../src/utils/requestId.ts'), 'utf8')
  const compiled = ts.transpileModule(source, {
    compilerOptions: { target: ts.ScriptTarget.ES2020, module: ts.ModuleKind.CommonJS },
  }).outputText
  const exports = {}
  vm.runInNewContext(compiled, { exports, crypto })
  return exports.createRequestId
}

test('HTTP browsers without randomUUID can create distinct valid request IDs', () => {
  const create = load({ getRandomValues: array => webcrypto.getRandomValues(array) })
  const ids = Array.from({ length: 100 }, () => create())
  assert.equal(new Set(ids).size, ids.length)
  for (const id of ids) assert.match(id, /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/)
})

test('secure contexts retain the native UUID implementation', () => {
  const create = load({ randomUUID: () => 'native-id' })
  assert.equal(create(), 'native-id')
})
