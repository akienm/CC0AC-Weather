package org.cc0ac.weather;

import android.app.Activity;
import android.appwidget.AppWidgetManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.text.InputType;
import android.view.Gravity;
import android.view.Menu;
import android.view.MenuItem;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.Map;

/** The app: your station's dashboard. The first time, it asks for the station's address;
 *  after that, opening the app (or tapping a widget) shows the dashboard straight away.
 *  A widget's tap opens that widget's own station here, and doesn't change the app's. */
public class MainActivity extends Activity {
    static final String PREFS = "app";
    static final String EXTRA_URL = "org.cc0ac.weather.URL";
    private static final int MENU_RELOAD = 1, MENU_WIDGET = 2, MENU_STATION = 3, MENU_START_OVER = 4;
    private static final long STALE_MS = 10 * 60_000L;   // back after this long: load fresh readings

    private WebView web;
    private FrameLayout dashRoot;
    private LinearLayout problem;
    private TextView problemText;
    private String showing = "";      // the station on screen
    private boolean failed;
    private long loadedAt;

    /** The app's station: the one set here, else the first widget's. "" when neither. */
    static String station(Context c) {
        String u = c.getSharedPreferences(PREFS, MODE_PRIVATE).getString("url", "");
        if (!u.isEmpty()) return u;
        for (Map.Entry<String, ?> e : Station.prefs(c).getAll().entrySet()) {
            if (e.getKey().endsWith(".url") && e.getValue() instanceof String && !((String) e.getValue()).isEmpty()) {
                return (String) e.getValue();
            }
        }
        return "";
    }

    static void setStation(Context c, String url) {
        c.getSharedPreferences(PREFS, MODE_PRIVATE).edit().putString("url", url).apply();
    }

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        if (Build.VERSION.SDK_INT >= 33) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::back);
        }
        String asked = getIntent().getStringExtra(EXTRA_URL);
        String mine = station(this);
        if (mine.isEmpty() && asked != null && !asked.isEmpty()) setStation(this, mine = asked);
        if (mine.isEmpty()) showSetup();
        else showDashboard(asked != null && !asked.isEmpty() ? asked : mine);
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        setIntent(i);
        String asked = i.getStringExtra(EXTRA_URL);
        if (asked != null && !asked.isEmpty()) showDashboard(asked);
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (onDashboard() && System.currentTimeMillis() - loadedAt > STALE_MS) load();
    }

    // ---- the dashboard ----

    private void showDashboard(String url) {
        showing = url;
        if (dashRoot == null) {
            FrameLayout root = dashRoot = new FrameLayout(this);
            root.setFitsSystemWindows(true);   // clear of the status and navigation bars (edge to edge from target 35)
            web = new WebView(this);
            WebSettings s = web.getSettings();
            s.setUserAgentString(s.getUserAgentString() + " CC0AC-App");   // the dashboard offers no app to the app
            s.setJavaScriptEnabled(true);
            s.setDomStorageEnabled(true);
            s.setAllowFileAccess(false);
            s.setAllowContentAccess(false);
            web.setWebViewClient(new WebViewClient() {
                @Override
                public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                    Uri u = r.getUrl();
                    if (sameStation(u)) return false;   // the station's own pages stay here
                    try {
                        startActivity(new Intent(Intent.ACTION_VIEW, u));   // anywhere else: the browser
                    } catch (Exception ignored) {
                        // no app for that link
                    }
                    return true;
                }

                @Override
                public void onPageFinished(WebView v, String url) {
                    if (!failed) problem.setVisibility(View.GONE);   // an error page finishes too
                }

                @Override
                public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                    if (r.isForMainFrame()) unreachable(String.valueOf(e.getDescription()));
                }
            });
            root.addView(web);
            root.addView(problemPanel());
        }
        if (!onDashboard()) setContentView(dashRoot);   // first time, or back from the station screen
        setTitle(getString(R.string.app_name));
        load();
        invalidateOptionsMenu();
    }

    private boolean onDashboard() {
        return dashRoot != null && dashRoot.getParent() != null;
    }

    private boolean sameStation(Uri u) {
        Uri s = Uri.parse(showing);
        return u.getHost() != null && u.getHost().equalsIgnoreCase(s.getHost()) && u.getPort() == s.getPort();
    }

    private void load() {
        failed = false;
        loadedAt = System.currentTimeMillis();
        problem.setVisibility(View.GONE);
        web.loadUrl(showing);
    }

    /** The page didn't load. Say why in words to act on: the same reasons the widget's
     *  settings give, found by asking the station for current.js the way the widget does. */
    private void unreachable(String what) {
        failed = true;
        final String base = showing;
        problemText.setText("Can't reach your station at " + base + " (" + what + ").");
        problem.setVisibility(View.VISIBLE);
        new Thread(() -> {
            String why;
            try {
                Station.fetchJs(base, "current.js");
                return;   // it answers now: Try again will do
            } catch (Exception e) {
                why = Station.explain(e, base);
            }
            final String said = "Can't reach your station at " + base + ".\n\n" + why + "\n\n" + AWAY
                    + (base.contains(".local") ? "\n\nSome phones can't find .local names; try the station's number address." : "");
            runOnUiThread(() -> {
                if (failed && base.equals(showing)) problemText.setText(said);
            });
        }, "app-why").start();
    }

    static final String AWAY = "Away from home, the app can reach your station only if you've given it a way in: "
            + "Tailscale on the station and on this phone, or a port forward on your router. "
            + "The station's README says how, under \"Seeing it from outside your house\".";

    private View problemPanel() {
        int pad = dp(24);
        problem = new LinearLayout(this);
        problem.setOrientation(LinearLayout.VERTICAL);
        problem.setGravity(Gravity.CENTER);
        problem.setPadding(pad, pad, pad, pad);
        problem.setBackgroundColor(Color.parseColor("#101820"));
        problem.setVisibility(View.GONE);
        problemText = new TextView(this);
        problemText.setTextColor(Color.WHITE);
        problemText.setTextSize(17);
        problem.addView(problemText);
        Button again = new Button(this);
        again.setText("Try again");
        again.setOnClickListener(v -> load());
        problem.addView(again);
        Button change = new Button(this);
        change.setText("Change the station's address");
        change.setOnClickListener(v -> showSetup());
        problem.addView(change);
        return problem;
    }

    private void back() {
        if (onDashboard() && web.canGoBack()) {
            web.goBack();
        } else if (!onDashboard() && !station(this).isEmpty()) {
            showDashboard(station(this));   // Back from the station screen: the dashboard
        } else {
            finish();
        }
    }

    /** Before Android 13 Back comes here; from 13 it goes to the callback registered above. */
    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        back();
    }

    // ---- the menu ----

    @Override
    public boolean onCreateOptionsMenu(Menu m) {
        m.add(0, MENU_RELOAD, 0, "Reload");
        AppWidgetManager wm = getSystemService(AppWidgetManager.class);
        if (wm != null && wm.isRequestPinAppWidgetSupported()) m.add(0, MENU_WIDGET, 1, "Put a widget on the home screen");
        m.add(0, MENU_STATION, 2, "Station address");
        m.add(0, MENU_START_OVER, 3, "Start over");
        return true;
    }

    @Override
    public boolean onPrepareOptionsMenu(Menu m) {
        boolean dash = onDashboard();
        MenuItem r = m.findItem(MENU_RELOAD);
        if (r != null) r.setVisible(dash);
        return true;
    }

    @Override
    public boolean onOptionsItemSelected(MenuItem item) {
        switch (item.getItemId()) {
            case MENU_RELOAD: load(); return true;
            case MENU_WIDGET: pinWidget(this); return true;
            case MENU_STATION: showSetup(); return true;
            case MENU_START_OVER: askStartOver(); return true;
        }
        return super.onOptionsItemSelected(item);
    }

    /** Ask the launcher to place a widget. Placed this way, Android doesn't open the
     *  widget's settings, so WeatherWidget sets it up itself: the app's station, the
     *  outdoor sensor first (WeatherWidget.PINNED). */
    static void pinWidget(Activity a) {
        AppWidgetManager wm = a.getSystemService(AppWidgetManager.class);
        if (wm == null || !wm.isRequestPinAppWidgetSupported()) return;
        Intent done = new Intent(a, WeatherWidget.class).setAction(WeatherWidget.PINNED);
        wm.requestPinAppWidget(new ComponentName(a, WeatherWidget.class), null,
                android.app.PendingIntent.getBroadcast(a, 0, done,
                        android.app.PendingIntent.FLAG_UPDATE_CURRENT | android.app.PendingIntent.FLAG_MUTABLE));
    }

    /** Back to a fresh install, for a phone that changes hands (Akien 2026-12-25: "reset the
     *  app's data"): the station forgotten, here and in every widget, and the web view's saved
     *  pages and cookies cleared. Widgets on the home screen stay, asking to be set up. */
    private void askStartOver() {
        new android.app.AlertDialog.Builder(this)
                .setTitle("Start over?")
                .setMessage("Forgets the station's address, here and in your widgets, and everything the app "
                        + "saved. It opens on its first page, to be set up again.")
                .setPositiveButton("Start over", (d, w) -> startOver())
                .setNegativeButton("Cancel", null)
                .show();
    }

    private void startOver() {
        getSharedPreferences(PREFS, MODE_PRIVATE).edit().clear().commit();
        Station.prefs(this).edit().clear().commit();
        if (web != null) {
            web.stopLoading();
            web.clearCache(true);
            web.clearHistory();
        }
        android.webkit.CookieManager.getInstance().removeAllCookies(null);
        android.webkit.WebStorage.getInstance().deleteAllData();
        showing = "";
        AppWidgetManager wm = getSystemService(AppWidgetManager.class);
        if (wm != null) for (int id : WeatherWidget.ids(this)) WeatherWidget.draw(this, wm, id);
        showSetup();
    }

    // ---- the station's address ----

    private void showSetup() {
        int pad = dp(16);
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(pad, pad, pad, pad);
        box.addView(text("Your weather station's address", 20));
        box.addView(text("The address you open the dashboard at on your home Wi-Fi, such as 192.168.1.20 "
                + "or http://192.168.1.20:12345/.", 15));
        EditText url = new EditText(this);
        url.setSingleLine(true);
        url.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        url.setHint("http://192.168.1.20/");
        url.setText(station(this));
        box.addView(url);
        TextView status = text("", 15);
        Button open = new Button(this);
        open.setText("Open it");
        open.setOnClickListener(v -> look(Station.normalize(url.getText().toString()), status, open));
        box.addView(open);
        box.addView(status);
        box.addView(text("\n" + AWAY, 14));
        box.addView(text("\nThis app shows a CC0AC Weather station: free software for your own weather "
                + "station, running on a computer in your house. github.com/akienm/CC0AC-Weather", 14));
        ScrollView scroll = new ScrollView(this);
        scroll.setFitsSystemWindows(true);
        scroll.addView(box);
        setContentView(scroll);
        setTitle("Station address");
        invalidateOptionsMenu();
    }

    /** Check there's a station there before keeping the address: ask it for current.js. */
    private void look(String base, TextView status, Button open) {
        if (base.isEmpty()) {
            status.setText("Type the station's address first.");
            return;
        }
        status.setText("Looking at " + base + " …");
        open.setEnabled(false);
        new Thread(() -> {
            String err = null;
            try {
                Station.fetchJs(base, "current.js");
            } catch (Exception e) {
                err = "Couldn't reach a station at " + base + ". " + Station.explain(e, base)
                        + (base.contains(".local") ? "\nSome phones can't find .local names; try the station's number address." : "");
            }
            final String problem = err;
            runOnUiThread(() -> {
                open.setEnabled(true);
                if (problem != null) {
                    status.setText(problem);
                    return;
                }
                setStation(this, base);
                showDashboard(base);
            });
        }, "app-look").start();
    }

    private TextView text(String s, int sp) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(sp);
        t.setPadding(0, dp(6), 0, dp(6));
        t.setLayoutParams(new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        return t;
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }
}
