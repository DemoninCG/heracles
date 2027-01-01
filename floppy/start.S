| First code of the decompressed image. It does the work that the System file,
| the Segment Loader and Retro68's startup code do on a normal disk, then calls
| the unchanged main() of Heracles. Only the ROM is available.
|
| Enters with a2 = end of the image (start of BSS), a3 = raw tables.
| build.py supplies the capitalized symbols and builds the tables.

	.equ	BufPtr, 0x10C
	.equ	SysEvtMask, 0x144
	.equ	ScrDmpEnb, 0x15C
	.equ	SysZone, 0x2A6
	.equ	Key1Trans, 0x29E	| main keyboard
	.equ	Key2Trans, 0x2A2	| keypad
	.equ	BootDrive, 0x210
	.equ	VCBQueue, 0x358
	.equ	CurrentA5, 0x904
	.equ	CurStackBase, 0x908
	.equ	DragHook, 0x9F6
	.equ	TopMapHndl, 0xA50
	.equ	CurMap, 0xA5A
	.equ	Hooks, 0xA62		| busy flag of SystemTask, window and DeskHook ... SaveProc
	.equ	RomMapHndl, 0xB06
	.equ	ExitToShell, 0xC00+4*0x1F4	| entry in the Toolbox trap table

	.text
start:	lea	raw(%pc),%a1
	moveq	#(rawend-raw)/8-1,%d3
1:	move.l	(%a1)+,%a0
	move.l	(%a1)+,%d0
2:	move.b	(%a3)+,(%a0)+
	subq.l	#1,%d0
	bne.s	2b
	dbra	%d3,1b

	| The disk has branch targets in place of displacements, because calls
	| of the same function then look the same. a1 is at the end of this file.
1:	move.w	(%a1)+,%d0
	move.w	%d0,%d1
	and.w	#0xF0FF,%d0
	cmp.w	#0x6000,%d0		| bra, bsr, bcc with 16 bits
	beq.s	2f
	and.w	#0xF03F,%d1
	cmp.w	#0x403A,%d1		| lea, pea, jsr, jmp, tst (PC)
	bne.s	3f
2:	move.w	%a1,%d0
	sub.w	%d0,(%a1)+
3:	cmp.l	#CODE_END,%a1
	bcs.s	1b

	move.l	BufPtr:w,%sp		| the boot stack was in the way
	moveq	#0,%d0
1:	move.l	%d0,(%a2)+		| rounds up into the heap
	move.l	%d0,(%a2)+
	move.l	%d0,(%a2)+
	move.l	%d0,(%a2)+
	cmp.l	#HEAP,%a2
	bcs.s	1b

	move.l	%d0,-(%sp)
	move.l	%sp,%a5			| the Toolbox finds QuickDraw through (A5)
	move.l	%sp,CurrentA5:w
	move.l	%sp,CurStackBase:w

	moveq	#20,%d0
	.short	0xA06D			| _InitEvents, as in standard boot blocks
	move.b	#0x6F,SysEvtMask+1:w	| no key up or disk inserted events

	clr.l	VCBQueue:w		| no volumes

	| _InitApplZone starts the heap where the system heap ends. Make it
	| start after BSS instead.
	move.l	SysZone:w,%a2
	move.l	(%a2),%d3
	move.l	#HEAP-12,(%a2)
	.short	0xA02C
	move.l	%d3,(%a2)

	| The ROM leaves these at -1. _Launch would clear them.
	lea	Hooks:w,%a0
	moveq	#24,%d0
1:	clr.w	(%a0)+
	dbra	%d0,1b
	clr.l	DragHook:w
	| There is no file system, so nothing may mount or eject a volume.
	| This turns off the Command-Shift keys.
	clr.b	ScrDmpEnb:w

	| Put the menus and Monaco 9 in front of the ROM's resources. Each
	| reference holds a size and an address, and needs a handle.
	lea	REFERENCES+4,%a2
	moveq	#REFERENCE_COUNT-1,%d3
1:	move.l	(%a2)+,%d0
	move.l	(%a2),%a0
	.short	0xA9E3			| _PtrToHand
	bset	#5,(%a0)		| resource flag. The Font Manager insists.
	move.l	%a0,(%a2)+
	addq.l	#4,%a2
	dbra	%d3,1b
	move.l	RomMapHndl:w,RESOURCE_MAP+16
	move.l	#MAP_HANDLE,TopMapHndl:w
	move.w	#2,CurMap:w

	lea	key(%pc),%a0
	move.l	%a0,Key1Trans:w
	move.l	%a0,Key2Trans:w
	lea	quit(%pc),%a0
	move.l	%a0,ExitToShell:w
	jmp	MAIN

| Key code in d2 to character in d0. The System file normally supplies this.
key:	moveq	#0,%d0
	cmp.w	#KEY_COUNT,%d2
	bcc.s	1f
	lea	KEYS,%a0
	move.b	(%a0,%d2.w),%d0
1:	rts

| There is no Finder to return to. Eject the disk and restart.
quit:	moveq	#24,%d0
1:	clr.w	-(%sp)
	dbra	%d0,1b
	move.l	%sp,%a0
	move.w	BootDrive:w,22(%a0)
	move.w	#-5,24(%a0)		| .Sony
	move.w	#7,26(%a0)		| eject
	.short	0xA004			| _Control
	jmp	0x40000A

| Address and size of the tables that are not compressed
raw:	.long	RAW0, RAW0_SIZE
	.long	RAW1, RAW1_SIZE
	.long	RAW2, RAW2_SIZE
rawend:
