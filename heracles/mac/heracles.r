#include "Menus.r"
#include "Processes.r"

/* Request 3 MB preferred (down to 1 MB min) for 2 MB TT + engine tables on 4 MB Mac Plus */
resource 'SIZE' (-1) {
    dontSaveScreen,
    ignoreSuspendResumeEvents,
    enableOptionSwitch,
    canBackground,
    multiFinderAware,
    backgroundAndForeground,
    dontGetFrontClicks,
    ignoreChildDiedEvents,
    is32BitCompatible,
    notHighLevelEventAware,
    onlyLocalHLEvents,
    notStationeryAware,
    dontUseTextEditServices,
    reserved,
    reserved,
    reserved,
    3072 * 1024,
    1024 * 1024
};

resource 'MBAR' (128) {
    { 128, 129, 130 }
};

resource 'MENU' (128) {
    128, textMenuProc, 0x7FFFFFFD, enabled, apple,
    {
        "About Heracles...", noIcon, noKey, noMark, plain;
        "-", noIcon, noKey, noMark, plain;
    }
};

resource 'MENU' (129) {
    129, textMenuProc, allEnabled, enabled, "File",
    {
        "New Game", noIcon, "N", noMark, plain;
        "-", noIcon, noKey, noMark, plain;
        "Quit", noIcon, "Q", noMark, plain;
    }
};

resource 'MENU' (130) {
    130, textMenuProc, allEnabled, enabled, "Engine",
    {
        "Move Now", noIcon, "M", noMark, plain;
        "Flip Board", noIcon, "F", noMark, plain;
        "Cycle Book Mode", noIcon, "B", noMark, plain;
        "Ponder", noIcon, "P", noMark, plain;
        "-", noIcon, noKey, noMark, plain;
        "1 sec / move", noIcon, "1", noMark, plain;
        "3 sec / move", noIcon, "2", check, plain;
        "5 sec / move", noIcon, "3", noMark, plain;
        "15 sec / move", noIcon, "4", noMark, plain;
        "30 sec / move", noIcon, "5", noMark, plain;
        "Game / 15 min", noIcon, "6", noMark, plain;
        "40 / 2 hr (Tourn.)", noIcon, "7", noMark, plain;
    }
};
