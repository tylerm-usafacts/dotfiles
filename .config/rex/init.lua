local layout = require("projects")

local function checked(result, err)
  if err then error(err, 0) end
  return result
end

-- Rex has a session-order action, not a last-visited-session toggle.
-- Track only selections made by these actions, per client, until config reload.
local previous = {}

local function select_session(ctx, id)
  if ctx.origin ~= "key" and ctx.origin ~= "palette" then return end
  if id == ctx.session_id then return end
  rex.client.queue("session.select", { session_id = id })
  if ctx.client_id then previous[ctx.client_id] = ctx.session_id end
end

local function local_session_items()
  local items = {}
  for _, session in ipairs(checked(rex.call("session.list")).sessions or {}) do
    items[#items + 1] = { id = session.session_id, title = session.label, icon = "terminal" }
  end
  return items
end

rex.action{
  name = "pick_local_session",
  title = "Pick Local Session…",
  run = function(ctx)
    if ctx.server then
      rex.client.queue("session.switch")
      return
    end
    local id, reason = rex.ui.pick{ title = "Pick Local Session", items = local_session_items() }
    if id then select_session(ctx, id)
    elseif reason ~= "cancelled" then error("Session picker unavailable: " .. tostring(reason), 0) end
  end,
}

rex.action{
  name = "close_local_session",
  title = "Close Local Session…",
  run = function(ctx)
    if ctx.server then error("Close Local Session only works on local sessions.", 0) end
    local items = local_session_items()
    local id, reason = rex.ui.pick{ title = "Close Local Session", items = items }
    if not id then
      if reason ~= "cancelled" then error("Session picker unavailable: " .. tostring(reason), 0) end
      return
    end

    local target
    for _, item in ipairs(items) do
      if item.id == id then target = item; break end
    end
    if not target then error("Selected session was not in the list.", 0) end

    local choice, confirmation_reason = rex.ui.pick{
      title = "Close “" .. (target.title or id) .. "” and all its tabs?",
      items = {
        { id = "keep", title = "Keep Session" },
        { id = "close", title = "Close Session" },
      },
    }
    if choice == "close" then
      -- Attach to the exact session for the server call without selecting it in the app.
      checked(rex.call("session.attach", { session_id = id }))
      checked(rex.call("session.destroy", { session_id = id }))
    elseif not choice and confirmation_reason ~= "cancelled" then
      error("Session confirmation unavailable: " .. tostring(confirmation_reason), 0)
    end
  end,
}

rex.action{
  name = "last_local_session",
  title = "Last Local Session",
  run = function(ctx)
    if ctx.server then error("Last Local Session only tracks local sessions.", 0) end
    local id = previous[ctx.client_id]
    if id then
      for _, session in ipairs(checked(rex.call("session.list")).sessions or {}) do
        if session.session_id == id then
          select_session(ctx, id)
          return
        end
      end
      previous[ctx.client_id] = nil
    end
    error("No previous session tracked. Switch with the local picker or project shortcut first.", 0)
  end,
}

rex.action{
  name = "open_dev_project",
  title = "Open Dev Project",
  run = function(ctx)
    local result = layout.open(ctx)
    select_session(ctx, result.session_id)
    return result
  end,
}

for chord, direction in pairs({ ["cmd+d"] = "vertical", ["cmd+r"] = "horizontal" }) do
  local axis = direction
  rex.bind(chord, function(ctx)
    if not ctx.block_id then return true end
    local ok, cwd = pcall(layout.pane_cwd, ctx.block_id)
    checked(rex.session.new_split{
      anchor_id = ctx.block_id,
      direction = axis,
      side = "after",
      ratio = 0.7, -- Space given to the original pane.
      layout = layout.terminal(ok and cwd),
      focus = true,
    })
    return true
  end)
end

rex.action{
  name = "confirm_close_tab",
  title = "Close Tab with Confirmation…",
  run = function(ctx)
    if not ctx.session_id or not ctx.block_id then return end
    local block = checked(rex.session.describe_block{ block_id = ctx.block_id }).block
    if not block.window_id or block.window_id == "" then return end
    local choice, reason = rex.ui.pick{
      title = "Close this tab and all its panes?",
      items = {
        { id = "cancel", title = "Keep Tab" },
        { id = "close", title = "Close Tab" },
      },
    }
    if choice == "close" then
      checked(rex.session.close_window{ window_id = block.window_id, undoable = true })
    elseif not choice and reason ~= "cancelled" then
      error("Tab confirmation unavailable: " .. tostring(reason), 0)
    end
  end,
}

-- Don't fall back to a displaced Rex action when its replacement is unavailable.
rex.unbind("cmd+d", "pane.split.right")
rex.unbind("cmd+r", "session.refresh")
rex.unbind("cmd+k", "session.switch")
rex.unbind("shift+cmd+s", "client.tab_style.toggle")
rex.unbind("cmd+n", "session.new")
rex.unbind("cmd+w", "client.close")
rex.unbind("cmd+w", "pane.close")

rex.bind("cmd+h", "pane.focus", { direction = "left", wrap = false })
rex.bind("cmd+j", "pane.focus", { direction = "down", wrap = false })
rex.bind("cmd+k", "pane.focus", { direction = "up", wrap = false })
rex.bind("cmd+l", "pane.focus", { direction = "right", wrap = false })
rex.bind("shift+cmd+k", "com.superlogical.terminal.clear")
rex.bind("cmd+s", "pick_local_session")
rex.bind("alt+cmd+s", "close_local_session")
rex.bind("shift+cmd+s", "last_local_session")
rex.bind("cmd+n", "open_dev_project")
rex.bind("cmd+w", "confirm_close_tab")
rex.bind("cmd+e", "pane.close")
-- Cmd+Q remains macOS's native Quit Rex.
