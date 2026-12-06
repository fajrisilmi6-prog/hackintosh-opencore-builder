DefinitionBlock ("", "SSDT", 2, "MSIT15", "XOSI", 0x00001000)
{
    Method (XOSI, 1, NotSerialized)
    {
        Local0 = Package (0x08)
            {
                "Windows 2015",
                "Windows 2016",
                "Windows 2017",
                "Windows 2018",
                "Windows 2019",
                "Windows 2020",
                "Windows 2021",
                "Windows 2022"
            }
        If (_OSI ("Darwin"))
        {
            Return ((Zero != Match (Local0, MEQ, Arg0, MTR, Zero, Zero)))
        }
        Else
        {
            Return (_OSI (Arg0))
        }
    }
}
