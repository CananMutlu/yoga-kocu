using System;
using System.Collections.Generic;
using System.Net;
using System.Net.Sockets;
using System.Threading.Tasks;

/// <summary>Kocu yerel agda arar: x.y.z.1-254 adreslerinde 5000 portu acik olanlari dondurur.</summary>
public static class KocBulucu
{
    public const int Port = 5000;

    public static async Task<List<string>> AcikAdresler()
    {
        string ip = YerelIp();
        var bulunan = new List<string>();
        if (ip == null) return bulunan;
        string onek = ip.Substring(0, ip.LastIndexOf('.') + 1);
        for (int bas = 1; bas < 255; bas += 64)         // ayni anda en cok 64 baglanti
        {
            var isler = new List<Task<string>>();
            for (int i = bas; i < Math.Min(bas + 64, 255); i++) isler.Add(Dene(onek + i));
            foreach (var a in await Task.WhenAll(isler)) if (a != null) bulunan.Add(a);
        }
        return bulunan;
    }

    static async Task<string> Dene(string ip)
    {
        using (var c = new TcpClient())
        {
            var baglan = c.ConnectAsync(ip, Port);
            _ = baglan.ContinueWith(b => b.Exception, TaskContinuationOptions.OnlyOnFaulted);
            return await Task.WhenAny(baglan, Task.Delay(800)) == baglan && baglan.Status == TaskStatus.RanToCompletion
                ? ip + ":" + Port : null;
        }
    }

    /// <summary>Wi-Fi'daki adres; UDP connect aga paket gondermez.</summary>
    static string YerelIp()
    {
        try
        {
            using (var s = new Socket(AddressFamily.InterNetwork, SocketType.Dgram, ProtocolType.Udp))
            {
                s.Connect("10.255.255.255", 1);
                return ((IPEndPoint)s.LocalEndPoint).Address.ToString();
            }
        }
        catch (SocketException) { return null; }
    }
}
