// Start the editor's own chat command with its registered local model and MCP tool.
const fs = require('node:fs/promises')
const path = require('node:path')
const vscode = require('vscode')

const delay = ms => new Promise(resolve => setTimeout(resolve, ms))
async function write(root, name, value) {
  const file = path.join(root, name)
  await fs.writeFile(file + '.tmp', value)
  await fs.rename(file + '.tmp', file)
}
exports.run = async () => {
  const root = process.env.OPENJIUWEN_ACCEPTANCE_DIRECTORY
  try {
    await vscode.commands.executeCommand('workbench.action.chat.open', {query:'', isPartialQuery:true})
    if (!vscode.extensions.getExtension('GitHub.copilot-chat')) {
      // A fresh profile can initially disable the built-in chat extension.
      // Use the editor's normal Enable All for This Workspace action in this empty test project.
      await vscode.commands.executeCommand('extension.open', 'GitHub.copilot-chat')
      const enable = 'workbench.extensions.action.enableAllWorkspace'
      for (let i=0; i<30 && !(await vscode.commands.getCommands()).includes(enable); i++) await delay(250)
      await vscode.commands.executeCommand(enable)
      await vscode.commands.executeCommand('workbench.action.chat.open', {query:'', isPartialQuery:true})
    }
    let extension
    for (let attempt=0; attempt<60 && !extension; attempt++) {
      extension = vscode.extensions.getExtension('GitHub.copilot-chat')
      if (!extension) await delay(350)
    }
    if (!extension) throw Error('The editor did not enable its built-in GitHub Copilot Chat provider during setup')
    await extension.activate()
    await vscode.commands.executeCommand('workbench.mcp.startServer', '*', {waitForLiveTools: true})
    const until = Date.now() + 60000
    let tools, models
    while (Date.now() < until) {
      tools = vscode.lm.tools.filter(tool => tool.name.endsWith('_computer_use'))
      models = await vscode.lm.selectChatModels({vendor: 'customendpoint'})
      if (tools.length === 1 && models.length === 1) break
      await delay(400)
    }
    if (tools.length !== 1 || models.length !== 1) throw Error(`Registered ${tools.length} test tools and ${models.length} loopback models`)
    const selected = models[0]
    await write(root, 'provider.json', JSON.stringify({model: selected.id, tool: tools[0].name, extension: extension.packageJSON.version}))
    await vscode.commands.executeCommand('workbench.action.chat.open', {
      mode: 'agent', query: process.env.OPENJIUWEN_ACCEPTANCE_PROMPT,
      toolsInclude: [tools[0].name], toolIds: [tools[0].name], modelSelector: {vendor: selected.vendor, id: selected.id},
    })
    for (let i=0; i<480; i++) {
      try { await fs.access(path.join(root, 'finished')); return }
      catch(error) { if (error.code !== 'ENOENT') throw error }
      await delay(500)
    }
    throw Error('Chat verification did not finish')
  } catch (error) {
    await write(root, 'error.txt', error?.stack || String(error) || 'The GitHub Copilot Chat extension failed to activate')
    throw error
  }
}
