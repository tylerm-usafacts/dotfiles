local M = {}

local commands = {
  { "nvim" },
  { "lazygit" },
  { "opencode" },
  { "gh", "dash" },
}

local function checked(result, err)
  if err then error(err, 0) end
  return result
end

local function exec(argv, opts)
  local result = checked(rex.exec(argv, opts))
  if not result.ok then error(result.stderr ~= "" and result.stderr or "Failed: " .. argv[1], 0) end
  return result.stdout
end

function M.terminal(cwd, command)
  return rex.layout.block{
    flavor = "com.superlogical.terminal.shell",
    options = cwd and { cwd = cwd, command = command } or nil,
  }
end

local function find_session(label, id)
  for _, session in ipairs(checked(rex.call("session.list")).sessions or {}) do
    if session.label == label and (not id or session.session_id == id) then
      return session.session_id
    end
  end
end

function M.pane_cwd(block_id)
  local process = checked(rex.block.call("com.superlogical.terminal", "process", { block_id = block_id }))
  local foreground = process.foreground
  local cwd = type(foreground) == "table" and foreground.cwd
  if type(cwd) == "string" and cwd:sub(1, 1) == "/" then return cwd end
end

function M.open(ctx)
  -- Canonicalization and command preflight run on the Mac, not on a remote host.
  if ctx.server then error("Open Dev Project only supports local sessions.", 0) end
  if not ctx.block_id then error("Open Dev Project needs a terminal pane.", 0) end
  local cwd = M.pane_cwd(ctx.block_id)
  if not cwd then error("Could not find the invoking terminal's directory.", 0) end
  cwd = exec({ "/bin/pwd", "-P" }, { cwd = cwd, timeout = 3 }):gsub("\n$", "")

  local hash = exec({ "/usr/bin/shasum", "-a", "256" }, { stdin = cwd, timeout = 3 }):match("^([0-9a-f]+)")
  if not hash or #hash ~= 64 then error("Could not fingerprint project directory.", 0) end
  local name = cwd:match("([^/]+)$") or "root"
  if #name > 80 then name = "project" end
  local label = "dev: " .. name .. " [" .. hash:sub(1, 32) .. "]"
  local existing = find_session(label)
  if existing then return { session_id = existing, created = false } end

  -- Match the login zsh environment used by these dotfiles. Never interpolate the cwd.
  exec({ "/bin/zsh", "-lic", [[
    for tool in nvim opencode lazygit gh; do
      command -v "$tool" >/dev/null || { print -u2 "Missing dev layout command: $tool"; exit 1; }
    done
    gh dash --help >/dev/null || { print -u2 "Missing or unusable gh dash extension"; exit 1; }
  ]] }, { cwd = cwd, timeout = 10 })
  existing = find_session(label)
  if existing then return { session_id = existing, created = false } end

  local key = "dotfiles-dev-" .. hash
  for _ = 1, 3 do
    -- One transaction creates all tabs. The key deduplicates concurrent presses.
    local result = checked(rex.call("session.create", {
      label = label,
      idempotency_key = key,
      initial_windows = {
        { window_label = "nvim + lazygit", layout = rex.layout.horizontal(
          0.5, M.terminal(cwd, commands[1]), M.terminal(cwd, commands[2])
        ) },
        { window_label = "opencode", layout = M.terminal(cwd, commands[3]) },
        { window_label = "gh dash", layout = M.terminal(cwd, commands[4]) },
      },
    }))
    if find_session(label, result.session_id) then
      return { session_id = result.session_id, created = true }
    end
    -- The cached response can refer to a session just closed by the user.
    key = hash .. ":" .. result.session_id
  end
  error("The project session disappeared during creation; retry from its directory.", 0)
end

return M
