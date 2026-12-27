package coop.wealthbridge.app;

import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;

import androidx.core.content.FileProvider;

import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;

/**
 * Minimal first-party Capacitor plugin that powers in-app updates for the
 * direct-APK (sideload) distribution channel.
 *
 * <p>Capabilities exposed to the web layer:
 * <ul>
 *   <li>{@code getAppInfo()} — the installed {@code versionCode}/{@code versionName}.</li>
 *   <li>{@code canInstall()} — whether this app may launch the package installer
 *       (the "install unknown apps" grant on Android 8+).</li>
 *   <li>{@code openInstallSettings()} — opens that grant screen for this app.</li>
 *   <li>{@code installApk(url, fileName)} — downloads the APK to the app cache,
 *       sanity-checks it, then launches the system installer via FileProvider.</li>
 * </ul>
 *
 * <p>Android itself only lets an APK with the <em>same signing key</em> replace
 * an installed app, so a mis-signed or tampered download cannot take over the
 * install; this plugin still validates the package name and that the download is
 * a newer version so failures are reported cleanly.
 */
@CapacitorPlugin(name = "WealthbridgeUpdater")
public class WealthbridgeUpdaterPlugin extends Plugin {

    private static final String UPDATE_DIR = "updates";

    /** Current installed version code/name. */
    @PluginMethod
    public void getAppInfo(PluginCall call) {
        try {
            Context ctx = getContext();
            PackageInfo pi = ctx.getPackageManager().getPackageInfo(ctx.getPackageName(), 0);
            long code = (Build.VERSION.SDK_INT >= 28) ? pi.getLongVersionCode() : pi.versionCode;
            JSObject ret = new JSObject();
            ret.put("versionCode", code);
            ret.put("versionName", pi.versionName);
            call.resolve(ret);
        } catch (Exception e) {
            call.reject("Could not read the installed version: " + e.getMessage());
        }
    }

    /** Whether the package installer may be launched by this app. */
    @PluginMethod
    public void canInstall(PluginCall call) {
        JSObject ret = new JSObject();
        ret.put("allowed", installsAllowed());
        call.resolve(ret);
    }

    /** Opens the system "install unknown apps" screen for this package (Android 8+). */
    @PluginMethod
    public void openInstallSettings(PluginCall call) {
        Context ctx = getContext();
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            try {
                Intent intent = new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES);
                intent.setData(Uri.parse("package:" + ctx.getPackageName()));
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                ctx.startActivity(intent);
                call.resolve();
                return;
            } catch (Exception e) {
                call.reject("Could not open the install-permission screen: " + e.getMessage());
                return;
            }
        }
        // Pre-Android 8 has no per-app grant; the installer handles it directly.
        call.resolve();
    }

    /** Downloads the APK then launches the system installer. */
    @PluginMethod
    public void installApk(final PluginCall call) {
        final String url = call.getString("url");
        if (url == null || url.isEmpty()) {
            call.reject("A 'url' is required.");
            return;
        }
        try {
            Uri parsed = Uri.parse(url);
            String scheme = parsed.getScheme() != null ? parsed.getScheme().toLowerCase() : "";
            String host = parsed.getHost() != null ? parsed.getHost().toLowerCase() : "";
            boolean allowedHost = host.equals("wealthbridge-app.onrender.com")
                || host.equals("github.com")
                || host.endsWith(".githubusercontent.com");
            if (!"https".equals(scheme) || !allowedHost) {
                call.reject("Update URL must use HTTPS from an authorized Wealthbridge host.");
                return;
            }
        } catch (Exception ex) {
            call.reject("Invalid update URL.");
            return;
        }
        final String expectedSha256 = call.getString("sha256", "").trim().toLowerCase();
        final String fileName = call.getString("fileName", "wealthbridge-update.apk");
        if (!installsAllowed()) {
            call.reject("INSTALL_PERMISSION_REQUIRED");
            return;
        }
        final Context ctx = getContext();

        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    File dir = new File(ctx.getCacheDir(), UPDATE_DIR);
                    if (!dir.exists() && !dir.mkdirs()) {
                        call.reject("Could not prepare the download folder.");
                        return;
                    }
                    File apk = new File(dir, sanitize(fileName));
                    HttpURLConnection conn = (HttpURLConnection) new URL(url).openConnection();
                    conn.setInstanceFollowRedirects(true);
                    conn.setConnectTimeout(20000);
                    conn.setReadTimeout(90000);
                    conn.connect();
                    int status = conn.getResponseCode();
                    if (status != HttpURLConnection.HTTP_OK) {
                        call.reject("Download failed (HTTP " + status + ").");
                        return;
                    }
                    InputStream in = conn.getInputStream();
                    FileOutputStream out = new FileOutputStream(apk);
                    MessageDigest digest = MessageDigest.getInstance("SHA-256");
                    try {
                        byte[] buffer = new byte[16384];
                        int read;
                        while ((read = in.read(buffer)) > 0) {
                            out.write(buffer, 0, read);
                            digest.update(buffer, 0, read);
                        }
                        out.flush();
                    } finally {
                        try { out.close(); } catch (Exception ignored) {}
                        try { in.close(); } catch (Exception ignored) {}
                    }

                    if (!expectedSha256.isEmpty()) {
                        byte[] hashBytes = digest.digest();
                        StringBuilder hex = new StringBuilder(hashBytes.length * 2);
                        for (byte b : hashBytes) {
                            hex.append(String.format("%02x", b & 0xff));
                        }
                        if (!expectedSha256.equals(hex.toString())) {
                            apk.delete();
                            call.reject("Update package failed SHA-256 integrity verification.");
                            return;
                        }
                    }

                    PackageManager pm = ctx.getPackageManager();
                    PackageInfo archive = pm.getPackageArchiveInfo(apk.getAbsolutePath(), 0);
                    if (archive == null || !ctx.getPackageName().equals(archive.packageName)) {
                        apk.delete();
                        call.reject("The downloaded file is not a valid Wealthbridge app package.");
                        return;
                    }
                    long newCode = (Build.VERSION.SDK_INT >= 28) ? archive.getLongVersionCode() : archive.versionCode;
                    PackageInfo installed = pm.getPackageInfo(ctx.getPackageName(), 0);
                    long curCode = (Build.VERSION.SDK_INT >= 28) ? installed.getLongVersionCode() : installed.versionCode;
                    if (newCode <= curCode) {
                        apk.delete();
                        call.reject("The downloaded file is not newer than the installed app.");
                        return;
                    }

                    Uri uri = FileProvider.getUriForFile(ctx, ctx.getPackageName() + ".fileprovider", apk);
                    Intent intent = new Intent(Intent.ACTION_VIEW);
                    intent.setDataAndType(uri, "application/vnd.android.package-archive");
                    intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
                    ctx.startActivity(intent);

                    JSObject ret = new JSObject();
                    ret.put("installing", true);
                    ret.put("versionCode", newCode);
                    call.resolve(ret);
                } catch (Exception e) {
                    call.reject("Could not install the update: " + e.getMessage());
                }
            }
        }).start();
    }

    private boolean installsAllowed() {
        Context ctx = getContext();
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            return ctx.getPackageManager().canRequestPackageInstalls();
        }
        return true;
    }

    private static String sanitize(String name) {
        String cleaned = name.replaceAll("[^A-Za-z0-9._-]", "_");
        return cleaned.endsWith(".apk") ? cleaned : cleaned + ".apk";
    }
}
