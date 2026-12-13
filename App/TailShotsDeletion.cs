using System;
using System.IO;
using System.Security.Cryptography;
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

    public static Task<string> AfterSend(string path, SafeFileHandle sentFile, object enabled)
    {
        // PowerShell coerces even the string "false" to true in a Boolean comparison.
        if (!(enabled is bool) || !(bool)enabled) return null;
        return DeleteIfUnchanged(path, sentFile);
    }

    // The caller holds the entry open without sharing writes or renames during each read.
    private static string Fingerprint(string path)
    {
        try
        {
            using (var hash = SHA256.Create())
            using (var stream = File.Open(path, FileMode.Open, FileAccess.Read, FileShare.Read | FileShare.Delete))
                return Convert.ToBase64String(hash.ComputeHash(stream));
        }
        catch (IOException) { return null; }
        catch (UnauthorizedAccessException) { return null; }
        catch (CryptographicException) { return null; }
    }

    private static async Task<string> DeleteIfUnchanged(string path, SafeFileHandle sentFile)
    {
        FileInfoNative original;
        if (!GetFileInformationByHandle(sentFile, out original) || original.Links != 1)
            return "Kept screenshot. Could not uniquely identify the sent file.";

        string sentHash = Fingerprint(path);
        if (sentHash == null)
            return "Kept screenshot. Could not verify the sent content.";
        await Task.Delay(TimeSpan.FromSeconds(5)).ConfigureAwait(false);
        // Open the entry itself, excluding concurrent writers and renames. Delete through
        // this verified handle so a replacement at the same path cannot be removed.
        const uint deleteAndReadAttributes = 0x10080, openReparsePoint = 0x00200000;
        using (var file = CreateFile(path, deleteAndReadAttributes, FileShare.Read, IntPtr.Zero,
                                     FileMode.Open, openReparsePoint, IntPtr.Zero))
        {
            FileInfoNative current;
            if (file.IsInvalid || !GetFileInformationByHandle(file, out current))
                return "Could not delete screenshot. Check folder permissions and file access.";
            if ((current.Attributes & (uint)FileAttributes.ReparsePoint) != 0 || current.Links != 1
                || !original.Matches(current) || Fingerprint(path) != sentHash)
                return "Kept screenshot. The file changed after sending.";
            byte deleteFile = 1;
            if (!SetFileInformationByHandle(file, 4, ref deleteFile, 1))
                return "Could not delete screenshot. Check file permissions.";
        }
        return "Deleted local screenshot after successful transfer.";
    }
}
