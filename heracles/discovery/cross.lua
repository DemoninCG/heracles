-- D30: control an unmodified System 6 guest via the published RAM mailbox.
-- The driver writes commands.lua in a private, temporary working directory.
local jobs, settle, bank_offset = dofile("commands.lua")
local machine = manager.machine
local s = machine.devices[":maincpu"].spaces["program"]
local frame, mb, ready, current, begin, start = 0, nil, nil, 0

local function live()
    assert(s:read_u32(mb + 8) == 1 and s:read_u32(mb + 56) == 1572864)
    if bank_offset == 0 then return 0 end
    local bank = s:read_u32(mb + bank_offset)
    assert(bank > 0 and bank % 2 == 0 and bank + 588288 <= 0x400000)
    -- Actual white knight b1 <-> c3 cells, not just a non-null root.
    local a = s:read_u32(bank + 4 * 0x201)
    local b = s:read_u32(bank + 4 * 0x222)
    local delta = s:read_u32(a + 4 * 0x22)
    assert(delta >= bank + 213504 and delta + 96 <= bank + 588288)
    assert(delta + s:read_u32(b + 4) == 0x100000000)
    return bank
end

local function locate()
    local ram = s:read_range(0, 0x3fffff, 8)
    local i = 1
    while i do
        i = ram:find("HRC1MAIL", i, true)
        if i then
            local p = i - 1
            if s:read_u32(p + 8) == 1 and s:read_u32(p + 56) ~= 0 then
                assert(not mb and p % 2 == 0)
                mb = p
            end
            i = i + 8
        end
    end
    if mb then
        ready = frame + settle
        print("BOOT", frame, s:read_u32(0x16a), mb, s:read_u32(mb + 56), live())
    end
end

local function run()
    frame = frame + 1
    if not mb then
        assert(frame < 9000, "boot timeout")
        if frame % 120 == 0 then locate() end
        return
    end
    if frame < ready then return end
    if s:read_u32(mb + 12) ~= 0 then
        assert(frame - begin < 36000, "command timeout")
        return
    end
    local now = s:read_u32(0x16a)
    if current > 0 then
        assert(s:read_u32(mb + 16) == 2, "failed command " .. current)
        if jobs[current][1] == 3 then
            local move = s:read_range(mb + 60, mb + 67, 8):match("^[a-h][1-8][a-h][1-8][nbrq]?")
            assert(move)
            print("SEARCH", current, move, s:read_i32(mb + 40), s:read_u32(mb + 44),
                  s:read_u32(mb + 48), s:read_u32(mb + 52), start, now, begin, frame, live())
        end
    end
    if current == #jobs then
        print("DONE", current)
        machine:exit()
        return
    end
    current = current + 1
    local cmd, arg = table.unpack(jobs[current])
    if cmd == 1 or cmd == 2 then
        local dest = mb + (cmd == 1 and 68 or 60)
        for i = 1, #arg do s:write_u8(dest + i - 1, arg:byte(i)) end
        s:write_u8(dest + #arg, 0)
    elseif cmd == 3 then
        for i = 20, 28, 4 do s:write_u32(mb + i, 0) end
        s:write_u32(mb + 32, arg)
    else
        assert(cmd == 4)
    end
    begin, start = frame, now
    s:write_u32(mb + 16, 0)
    s:write_u32(mb + 12, cmd)
end

cross_subscription = emu.add_machine_frame_notifier(function()
    local ok, why = pcall(run)
    if not ok then print("FAIL", why); machine:exit() end
end)
