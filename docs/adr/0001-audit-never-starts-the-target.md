# The audit never starts or connects to its target

`skillctl audit` only reads files. It never runs, installs or imports an audit target, and never connects to an MCP server, because starting a malicious MCP server is the attack itself. The accepted cost is that the audit cannot see tool descriptions or behaviour that exist only while a server runs; seeing them would need a sandbox and is a separate decision.
