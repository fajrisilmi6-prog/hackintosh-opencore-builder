DefinitionBlock ("", "SSDT", 2, "MSIT15", "dGPUOff", 0x00001000)
{
    External (_SB_.PC00.PEG1.PEGP._OFF, MethodObj)

    Device (DGPO)
    {
        Name (_HID, "DGPO0000")
        Method (_INI, 0, NotSerialized)
        {
            If (_OSI ("Darwin"))
            {
                If (CondRefOf (\_SB.PC00.PEG1.PEGP._OFF))
                {
                    \_SB.PC00.PEG1.PEGP._OFF ()
                }
            }
        }
    }
}
