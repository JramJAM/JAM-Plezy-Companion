using System;
using System.ComponentModel;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using Microsoft.Win32.SafeHandles;

public static class TailShotsDeletion
{
    [StructLayout(LayoutKind.Sequential)]
    private struct FileInfoNative
    {
        public uint Attributes;
        public System.Runtime.InteropServices.ComTypes.FILETIME Created, Accessed, Written;
        public uint Volume, SizeHigh, SizeLow, Links, IndexHigh, IndexLow;

        public bool Matches(FileInfoNative other)
        {
            return Volume == other.Volume && IndexHigh == other.IndexHigh && IndexLow == other.IndexLow
                && SizeHigh == other.SizeHigh && SizeLow == other.SizeLow
                && Written.Equals(other.Written) && Created.Equals(other.Created);
        }
    }

    [DllImport("kernel32", SetLastError = true)]
    private static extern bool GetFileInformationByHandle(SafeFileHandle file, out FileInfoNative info);

    [DllImport("kernel32", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern SafeFileHandle CreateFile(string path, uint access, FileShare share,
        IntPtr security, FileMode mode, uint flags, IntPtr template);

    [DllImport("kernel32", SetLastError = true)]
    private static extern bool SetFileInformationByHandle(SafeFileHandle file, int infoClass,
        ref byte deleteFile, uint size);

    public static async Task<string> AfterSend(string path, SafeFileHandle sentFile)
    {
        string name = Path.GetFileName(path);
        FileInfoNative original;
        if (!GetFileInformationByHandle(sentFile, out original))
            return "Kept " + name + ": could not identify the sent file.";

        await Task.Delay(TimeSpan.FromSeconds(5)).ConfigureAwait(false);
        // Open the entry itself, excluding concurrent writers and renames. Delete through
        // this verified handle so a replacement at the same path cannot be removed.
        const uint deleteAndReadAttributes = 0x10080, openReparsePoint = 0x00200000;
        using (var file = CreateFile(path, deleteAndReadAttributes, FileShare.Read, IntPtr.Zero,
                                     FileMode.Open, openReparsePoint, IntPtr.Zero))
        {
            FileInfoNative current;
            if (file.IsInvalid || !GetFileInformationByHandle(file, out current))
                return "Could not delete " + name + ": " + new Win32Exception(Marshal.GetLastWin32Error()).Message;
            if ((current.Attributes & (uint)FileAttributes.ReparsePoint) != 0 || !original.Matches(current))
                return "Kept " + name + ": the file changed after sending.";
            byte deleteFile = 1;
            if (!SetFileInformationByHandle(file, 4, ref deleteFile, 1))
                return "Could not delete " + name + ": " + new Win32Exception(Marshal.GetLastWin32Error()).Message;
        }
        return "Deleted " + name + " after successful transfer.";
    }
}
