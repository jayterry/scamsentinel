package com.scamsentinel.demonotifier;

import android.Manifest;
import android.app.Activity;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.util.Base64;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONObject;
import java.nio.charset.StandardCharsets;

/** Generates real notifications under its own package; never impersonates another app. */
public class MainActivity extends Activity {
    private String pendingTitle, pendingMessage;
    private TextView status;
    private boolean remote;
    private static final String CHANNEL = "demo_messages";

    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        NotificationManager manager = getSystemService(NotificationManager.class);
        manager.createNotificationChannel(new NotificationChannel(CHANNEL, "Demo 模擬訊息", NotificationManager.IMPORTANCE_HIGH));
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        layout.setPadding(32, 64, 32, 40);
        ScrollView scroll = new ScrollView(this);
        scroll.addView(layout);
        setContentView(scroll);
        status = new TextView(this);
        status.setText("Demo 通知產生器\n這些是模擬訊息，來源不代表銀行、LINE 或物流公司。\n發送後回 ScamSentinel 選取通知送審。");
        layout.addView(status);
        add(layout, "正常包裹", "包裹配送", "您訂購的商品已送達取貨門市，請於三日內取貨。訂單與取貨資訊請至原購物 App 查詢。");
        add(layout, "可疑包裹", "包裹配送", "您的包裹因地址不完整暫停配送，請於今日內至 https://parcel-check.example 補繳 12 元，逾時將退件。");
        add(layout, "銀行通知（兩組共用）", "銀行交易通知", "【銀行交易通知】您的帳戶於 14:32 支出新臺幣 680 元。如非本人交易，請開啟銀行 App 查看交易明細，或撥打卡片背面客服電話查詢。");
        EditText custom = new EditText(this);
        custom.setHint("自訂測試訊息");
        layout.addView(custom);
        Button send = new Button(this);
        send.setText("發送自訂通知");
        send.setOnClickListener(v -> requestSend("自訂訊息", custom.getText().toString()));
        layout.addView(send);
        String payload = getIntent().getStringExtra("payload");
        if (payload != null) {
            remote = true;
            try {
                JSONObject data = new JSONObject(new String(Base64.decode(payload, Base64.DEFAULT), StandardCharsets.UTF_8));
                requestSend(data.getString("title"), data.getString("message"));
            } catch (Exception error) {
                status.setText("無法讀取通知內容：" + error.getMessage());
            }
        }
    }

    private void add(LinearLayout layout, String label, String title, String body) {
        Button button = new Button(this);
        button.setText(label);
        button.setOnClickListener(v -> { remote = false; requestSend(title, body); });
        layout.addView(button);
    }

    private void requestSend(String title, String body) {
        if (body.trim().isEmpty() || body.length() > 12000) {
            status.setText("請輸入 1–12000 字的訊息。");
            return;
        }
        pendingTitle = title;
        pendingMessage = body;
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 1);
        } else {
            send();
        }
    }

    private void send() {
        NotificationManager manager = getSystemService(NotificationManager.class);
        if (!manager.areNotificationsEnabled()) {
            status.setText("請在系統設定允許 Demo 通知產生器的通知。");
            return;
        }
        // One notification per case; re-sending replaces it instead of filling the inbox.
        manager.notify(1, new Notification.Builder(this, CHANNEL)
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentTitle(pendingTitle).setContentText(pendingMessage)
            .setStyle(new Notification.BigTextStyle().bigText(pendingMessage))
            .setSubText("Demo 模擬通知").setAutoCancel(true).build());
        status.setText("已發送模擬通知。請回 ScamSentinel 選取送審。");
        if (remote) finish();
    }

    @Override public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(requestCode, permissions, results);
        if (requestCode == 1 && results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED) send();
        else status.setText("尚未取得通知權限，請允許後再發送。");
    }
}
