-- Universal Hyprland input bridge & Shift gestures for Cajlatland Switcher.
-- Uses a non-blocking Unix datagram socket so Hyprland can never stall even
-- if the switcher daemon is stopped or restarting.
local runtime = os.getenv("XDG_RUNTIME_DIR")
local sock = runtime and (runtime .. "/cajlatland-switcher.sock") or nil
local bridge = nil

do
    local cache = os.getenv("XDG_CACHE_HOME") or ((os.getenv("HOME") or "") .. "/.cache")
    local so = cache .. "/cajlatland-switcher/build/wayland/libswitcher_lua.so"
    local loader = package and package.loadlib and package.loadlib(so, "luaopen_switcher_bridge")
    if loader then
        local ok, mod = pcall(loader)
        if ok and type(mod) == "table" and type(mod.send) == "function" then
            bridge = mod
        end
    end
end

local function emit(payload)
    if bridge and sock then
        bridge.send(sock, payload)
        return true
    end
    return false
end

local function send_gesture(event)
    if emit(event) then return end
    if not runtime then return end
    local pipe = io.open(runtime .. "/cajlatland-switcher.shift", "r+")
    if pipe then pipe:write(event); pipe:close() end
end

-- Forward all compositor keyboard events (xkb_keycode, time_ms, state) and
-- focus changes to the daemon over the non-blocking datagram socket.
if bridge and sock then
    hl.on("input.keyboard.key", function(xkb_code, time_ms, state)
        local mods = 0
        if hl.is_key_down("Shift_L") or hl.is_key_down("Shift_R") then mods = mods + 1 end
        if hl.is_key_down("Control_L") or hl.is_key_down("Control_R") then mods = mods + 2 end
        if hl.is_key_down("Alt_L") or hl.is_key_down("Alt_R") or hl.is_key_down("ISO_Level3_Shift") then mods = mods + 4 end
        if hl.is_key_down("Super_L") or hl.is_key_down("Super_R") then mods = mods + 8 end
        bridge.send(sock, string.format("K %d %d %d %d", xkb_code, state, mods, time_ms))
    end)
    hl.on("window.active", function()
        bridge.send(sock, "F")
    end)
end

-- Release bindings for a modifier alone are cancelled by Hyprland when it
-- participates in a shortcut. Both bindings let the original key through.
local pending, generation = nil, 0
local presses = {}
for _, side in ipairs({"L", "R"}) do
    local key = "Shift_" .. side
    local opposite = side == "L" and "Shift_R" or "Shift_L"
    hl.bind(side == "L" and "code:50" or "code:62", function()
        generation = generation + 1
        local token = generation
        presses[key] = token
        if hl.is_key_down(opposite) then
            presses = {}
            pending = nil
            send_gesture("p")
        else
            hl.timer(function()
                if presses[key] == token then presses[key] = nil end
            end, {timeout=200, type="oneshot"})
        end
    end, { non_consuming=true, ignore_mods=true, description="Switcher · Нажатие Shift" })
    hl.bind(key, function()
        if not presses[key] then return end
        presses[key] = nil
        if pending then
            pending = nil
            send_gesture("d")
        else
            send_gesture("s")
            local ticket = {}
            pending = ticket
            hl.timer(function()
                if pending == ticket then
                    pending = nil
                end
            end, {timeout=300, type="oneshot"})
        end
    end, { release=true, non_consuming=true, description="Switcher · Короткое нажатие Shift" })
end
