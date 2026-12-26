package org.cc0ac.weatherkiosk;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.text.InputType;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

/** The app's icon opens this: the switch for kiosk mode. */
public class InfoActivity extends Activity {
    private LinearLayout box;
    private int pad;

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        if (Kiosk.on(this)) {   // a kiosk's Home, or its icon: straight back to the weather
            Kiosk.open(this);
            finish();
            return;
        }
        pad = Math.round(16 * getResources().getDisplayMetrics().density);
        box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(pad, pad, pad, pad);

        heading("Kiosk mode");
        text("Turns this phone into a wall display: your station's dashboard, full screen, going dark "
                + "when nobody's touching it and waking at a touch, or always on if you'd rather. Android pins it to the screen and "
                + "asks you first. To leave, press Back, or tap the top-left corner five times quickly "
                + "for the kiosk's menu (keep the screen on, leave, or start over).\n\n"
                + "For a display nobody can leave (no lock screen, no way out), set up a freshly reset "
                + "phone with setup-phone.sh from a computer; the station's README says how.\n\n"
                + "For a home-screen widget and your dashboard on your own phone, install CC0AC Weather.");
        EditText url = new EditText(this);
        url.setSingleLine(true);
        url.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        url.setHint("http://192.168.1.20/");
        url.setText(Kiosk.suggestedUrl(this));
        box.addView(url);
        CheckBox home = new CheckBox(this);
        home.setText("Make it this phone's home screen, so it comes back after a restart");
        home.setChecked(true);
        box.addView(home);
        // Akien 2026-12-25: the bedroom likes it dark, the living room reads it from across the room.
        CheckBox awake = new CheckBox(this);
        awake.setText("Keep the screen on all the time (otherwise it goes dark after 10 minutes "
                + "without a touch, and a touch wakes it)");
        awake.setChecked(Config.load(this).sleepMinutes == 0);
        box.addView(awake);
        TextView problem = text("");
        Button start = new Button(this);
        start.setText("Start kiosk mode");
        start.setOnClickListener(v -> {
            String u = org.cc0ac.common.Address.normalize(url.getText().toString());
            if (u.isEmpty()) {
                problem.setText("Give it your station's address first: the one you open the dashboard at.");
                return;
            }
            Kiosk.start(this, u, home.isChecked(), awake.isChecked() ? 0 : Kiosk.SLEEP_MINUTES);
        });
        box.addView(start);

        ScrollView scroll = new ScrollView(this);
        scroll.setFitsSystemWindows(true);   // clear of the status and navigation bars (edge to edge from target 35)
        scroll.addView(box);
        setContentView(scroll);
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == Kiosk.ASK_HOME && Kiosk.on(this)) {
            Kiosk.open(this);   // whatever the answer: kiosk mode was asked for
            finish();
        }
    }

    private void heading(String s) {
        TextView t = new TextView(this);
        t.setTextSize(20);
        t.setPadding(0, box.getChildCount() == 0 ? 0 : pad * 2, 0, pad / 2);
        t.setText(s);
        box.addView(t);
    }

    private TextView text(String s) {
        TextView t = new TextView(this);
        t.setTextSize(16);
        t.setText(s);
        box.addView(t);
        return t;
    }
}
