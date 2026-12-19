-- D44b. Passive: read RAM only. The runner supplies W's on-disk sector.
local sector = "SECTOR"
local _, _, offset = dofile("commands.lua")
local machine = manager.machine
local s = machine.devices[":maincpu"].spaces["program"]
local frame = 0

local function capture()
    frame = frame + 1
    if frame % 120 ~= 0 then return end
    local ram = s:read_range(0, 0x3fffff, 8)
    local i = 1
    while true do
        i = ram:find("HRC1MAIL", i, true)
        if not i then break end
        local p = i - 1
        local match = p >= 492 and ram:sub(i - 492, i + 19) == sector
        local zero = ram:sub(i + 12, i + 55) == string.rep("\0", 44)
                 and ram:sub(i + 60, i + 255) == string.rep("\0", 196)
        local root, a, b, d, neg = 0, 0, 0, 0, 0
        if p + offset + 4 <= #ram then root = s:read_u32(p + offset) end
        if root > 0 and root + 564592 <= #ram and root % 2 == 0 then
            a, b = s:read_u32(root + 4 * 0x201), s:read_u32(root + 4 * 0x222)
            if a == root + 19884 and b == root + 16948 then
                d, neg = s:read_u32(a + 4 * 34), s:read_u32(b + 4)
            end
        end
        print("COPY", frame, p, s:read_u32(p+8), s:read_u32(p+12), s:read_u32(p+16),
              s:read_u32(p+56), match and 1 or 0, zero and 1 or 0, root, a, b, d, neg)
        i = i + 8
    end
    print("FRAME", frame, s:read_u32(0x16a))
    if frame == 4080 then machine:exit() end
end

echo_subscription = emu.add_machine_frame_notifier(function()
    local ok, why = pcall(capture)
    if not ok then print("FAIL", why); machine:exit() end
end)
