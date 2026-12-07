# openJiuwen Computer Use

This plugin gives a local agent the upstream `computer_use` tool. It can observe an application, return a screenshot, and act on a named control. Subsequent calls on the same MCP connection retain the Python variables and application handles.

The launcher needs [uv](https://docs.astral.sh/uv/getting-started/installation/) on the desktop where the agent runs. It downloads Python 3.12 and the platform wheel on first use. On macOS 14 or later with Apple Silicon, enable Accessibility and Screen Recording for the app that starts the agent. Windows uses the signed-in user's x64 desktop.

Try asking “Show me the window of my open text editor.” Hosts with a picture-in-picture interface can display the selected application; terminal sessions return the observation and screenshot in the tool result. [Installation and host validation](https://github.com/doujzc/computer-use-plugins)
