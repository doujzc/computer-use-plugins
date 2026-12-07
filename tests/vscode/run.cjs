const fs = require('node:fs/promises')
const path = require('node:path')
const vscode = require('vscode')

const wait = ms => new Promise(resolve => setTimeout(resolve, ms))
const folder = process.env.OPENJIUWEN_ACCEPTANCE_DIRECTORY
async function write(name, value) {
  const file = path.join(folder, name)
  await fs.writeFile(file + '.tmp', JSON.stringify(value))
  await fs.rename(file + '.tmp', file)
}
async function next(name) {
  const file = path.join(folder, name)
  for (let i = 0; i < 1200; i++) {
    try { return JSON.parse(await fs.readFile(file, 'utf8')) }
    catch (error) { if (error.code !== 'ENOENT') throw error }
    await wait(100)
  }
  throw Error('No test request from the local fixture')
}
exports.activate = () => {
  if (process.env.OPENJIUWEN_CHAT_ACCEPTANCE === '1') require('./chat.cjs').run().catch(() => {})
}
exports.run = async () => {
  try {
    await wait(850)
    await vscode.commands.executeCommand('workbench.mcp.startServer', '*', {waitForLiveTools: true})
    let tools = []
    for (let attempt = 0; attempt < 120; attempt++) {
      tools = vscode.lm.tools.filter(tool => tool.name.endsWith('_computer_use'))
      if (tools.length) break
      await wait(200)
    }
    if (tools.length !== 1) throw Error('Expected one desktop tool, found ' + tools.length)
    await write('ready.json', {version: vscode.version, tool: tools[0].name})
    for (let index = 1; ; index++) {
      const request = await next('request-' + index)
      if (request.done) return
      const response = await vscode.lm.invokeTool(tools[0].name, {
        input: {title: 'Verify desktop integration', code: request.code}, toolInvocationToken: undefined,
      })
      const content = response.content.map(part => {
        if (typeof part.value === 'string') return {type: 'text', text: part.value}
        if (part.data && part.mimeType) return {type: 'image', mimeType: part.mimeType, data: Buffer.from(part.data).toString('base64')}
        return {type: 'other', kind: part.constructor.name}
      })
      await write('response-' + index, content)
    }
  } catch (error) {
    await write('error.json', String(error))
    throw error
  }
}
