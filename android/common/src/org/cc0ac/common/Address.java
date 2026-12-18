package org.cc0ac.common;

/** A station's address as both apps keep it. Shared by CC0AC Weather and CC0AC Kiosk
 *  (android/common), so the two read an address typed into either the same way. */
public final class Address {
    private Address() {}

    /** "192.168.1.20" → "http://192.168.1.20/": a bare address is plain http at home.
     *  A pasted dashboard or charts link comes back to the station's own address. */
    public static String normalize(String url) {
        String u = url.trim();
        if (u.isEmpty()) return u;
        if (!u.matches("(?i)^https?://.*")) u = "http://" + u;
        int q = u.indexOf('?');
        if (q >= 0) u = u.substring(0, q);
        if (u.endsWith("/weather.html") || u.endsWith("/charts.html")) u = u.substring(0, u.lastIndexOf('/') + 1);
        if (!u.endsWith("/")) u += "/";
        return u;
    }
}
