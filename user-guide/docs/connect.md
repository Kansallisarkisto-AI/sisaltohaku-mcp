# Connect

The server is a *remote* MCP server. You give your assistant its address, and nothing is installed on your computer.

!!! note "Server address"
    `https://sisaltohaku.demo.kansallisarkisto.fi/mcp/`

    Keep the trailing slash. The server needs no sign-in and no password, so wherever a platform asks about authentication, choose *none* and leave any OAuth fields empty.

Platforms change their menus often, so each section links to the platform's own instructions. Your plan decides which of them you can use.

| Platform | Where | Good to know |
|---|---|---|
| [Claude](#claude) | Settings → Connectors | Paid plans; on Team and Enterprise an owner adds it |
| [ChatGPT](#chatgpt) | Developer mode, then Apps → Create | Web only; availability depends on your plan |
| [Le Chat](#le-chat-mistral) | Connectors → Add Connector | The account owner can add connectors |
| [Gemini](#gemini) | Connected apps, or the Gemini CLI | Reports differ on the web app; the CLI works |
| [Code editors](#code-editors) | A small `mcp.json` file | VS Code, Cursor and others |
| [Claude Code](#claude-code) | One command | For developers |

## Claude

Available in Claude and Claude Desktop on the Pro, Max, Team and Enterprise plans.

1. Open **Settings → Connectors** and choose **Add custom connector**.
2. Paste the server address. Leave the optional OAuth fields empty.
3. Click **Add**.
4. In a new chat, use the **+** button on the lower left, choose **Connectors**, and switch the connector on.

On Team and Enterprise plans only an organisation Owner can add the connector. Members then find it in their list and connect it.

Anthropic's instructions: [Getting started with custom connectors using remote MCP](https://support.claude.com/en/articles/11175166-getting-started-with-custom-connectors-using-remote-mcp).

## ChatGPT

Custom MCP servers are added in **Developer mode**, on the ChatGPT web site (not in the mobile apps). OpenAI's help article says full MCP support is rolling out to Business, Enterprise and Edu plans, and that Pro users can connect MCP servers with read and fetch permissions. This server only reads, so that is enough.

1. Turn on **Developer mode**. Look under **Settings → Apps → Advanced settings**; on some plans it is under **Settings → Security and login**. On Business plans an admin has to enable it.
2. Open **Settings → Apps** and choose **Create**.
3. Enter the server address, and choose *no authentication*.
4. Click **Scan Tools**, then **Create**.
5. In a new chat, select the app from the tools menu, or mention it in your message.

If your organisation publishes the app for everyone, ChatGPT keeps a snapshot of the server's tools. When the server is updated, an admin must refresh the tool list.

OpenAI's instructions: [Developer mode and MCP apps in ChatGPT](https://help.openai.com/en/articles/12584461-developer-mode-and-mcp-apps-in-chatgpt).

## Vibe (Mistral)

1. Open **Connectors** in Vibe. It sits under the **Context** tab, which was called **Intelligence** earlier.
2. Click **+ Add Connector** and open the **Custom MCP Connector** tab.
3. Give it a name without spaces or special characters, paste the server address, and add an optional description.
4. Click **Connect**.
5. In a new chat, switch the connector on in the tools menu.

Adding connectors is an admin task. On the Free, Pro and Student plans the account owner is the admin; on team plans, ask your admin. Vibe works with remote servers that use streamable HTTP, which this server does.

Mistral's instructions: [Configuring a custom connector](https://help.mistral.ai/en/articles/393572-configuring-a-custom-connector).

## Gemini

In the Gemini web app, custom MCP servers are added under **Settings → Connected apps**, using *Add a custom app* and the server address. We could not confirm from Google's own documentation whether the web app accepts a server that has no sign-in, and sources disagree. If it refuses, use the Gemini CLI.

The Gemini CLI reads its servers from `~/.gemini/settings.json`. Use `httpUrl` (not `url`) for a streamable HTTP server:

```json
{
  "mcpServers": {
    "kansallisarkisto": {
      "httpUrl": "https://sisaltohaku.demo.kansallisarkisto.fi/mcp/"
    }
  }
}
```

Google's instructions: [MCP servers with the Gemini CLI](https://github.com/google-gemini/gemini-cli/blob/main/docs/tools/mcp-server.md).

## Code editors

Editors that support MCP read the server list from a small JSON file.

**VS Code** (GitHub Copilot, in Agent mode): create `.vscode/mcp.json` in your project.

```json
{
  "servers": {
    "kansallisarkisto": {
      "type": "http",
      "url": "https://sisaltohaku.demo.kansallisarkisto.fi/mcp/"
    }
  }
}
```

**Cursor:** put this in `.cursor/mcp.json` (or `~/.cursor/mcp.json` for every project).

```json
{
  "mcpServers": {
    "kansallisarkisto": {
      "url": "https://sisaltohaku.demo.kansallisarkisto.fi/mcp/"
    }
  }
}
```

Other editors are similar, but the key names differ a little between products (`servers` or `mcpServers`, `type` or none). See the editor's own documentation; for VS Code: [Add and manage MCP servers](https://code.visualstudio.com/docs/copilot/customization/mcp-servers).

## Claude Code

```bash
claude mcp add --transport http kansallisarkisto https://sisaltohaku.demo.kansallisarkisto.fi/mcp/
```

## Check that it works

In a **new** chat, ask: *"Which collections do you have access to, and what is in them?"* The assistant should call the `describe_collections` tool and answer from it. If it doesn't seem to know about the server, start another new chat: assistants read the list of tools when a chat begins, so a chat started before you connected won't see it.

Assistants usually ask before using a tool the first time. These tools only read, so it is safe to allow them.

## Trying it without an assistant

[MCP Inspector](https://github.com/modelcontextprotocol/inspector) lets you call the tools by hand. Run `npx @modelcontextprotocol/inspector`, choose *Streamable HTTP*, and enter the server address. Leave optional fields empty.
