-- Samsung Galaxy Tab S5e (gts4lvwifi) panel calibration.
-- The FTS controller is mounted a quarter-turn from the native DSI panel.
hl.config({
  input = {
    touchdevice = {
      output = "DSI-1",
      transform = 3,
    },
  },
})

-- The board DTS maps pm8941_pwrkey to KEY_SCREENLOCK (evdev 152, XKB code:160);
-- forward it to omamobile-keys so short/long press and wake match phone.lua.
local hw_keys = { inclusive = false, list = { "hl-virtual-keyboard-squeekboard" } }
hl.unbind("XF86ScreenSaver")
hl.unbind("code:160")
o.bind("code:160", "Power key", "omamobile-keys power-down", { locked = true, device = hw_keys })
o.bind("code:160", "System menu", "omamobile-keys power-up", { locked = true, release = true, device = hw_keys })
