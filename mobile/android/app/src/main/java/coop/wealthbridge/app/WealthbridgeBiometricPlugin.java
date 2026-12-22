package coop.wealthbridge.app;

import android.content.Context;
import android.content.SharedPreferences;

import androidx.annotation.NonNull;
import androidx.biometric.BiometricManager;
import androidx.biometric.BiometricPrompt;
import androidx.core.content.ContextCompat;
import androidx.fragment.app.FragmentActivity;
import androidx.security.crypto.EncryptedSharedPreferences;
import androidx.security.crypto.MasterKey;

import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

import java.util.concurrent.Executor;

/**
 * Minimal first-party Capacitor plugin powering biometric sign-in.
 *
 * <p>It exposes two capabilities to the web layer:
 * <ul>
 *   <li>{@code authenticate()} — shows the Android system biometric prompt
 *       (fingerprint / face, with device-PIN fallback) and resolves only after a
 *       successful match.</li>
 *   <li>{@code getSecret()/setSecret()/deleteSecret()} — an encrypted vault
 *       backed by the Android Keystore ({@link EncryptedSharedPreferences}). The
 *       AES-256 master key never leaves the Keystore, so the stored device token
 *       is unreadable even if the app's private data directory is extracted.</li>
 * </ul>
 *
 * <p>It is deliberately dependency-free (no third-party plugin) so it always
 * compiles against the project's own AndroidX/Capacitor versions.
 */
@CapacitorPlugin(name = "WealthbridgeBiometric")
public class WealthbridgeBiometricPlugin extends Plugin {

    private static final String VAULT_FILE = "wmc_biometric_vault";
    private static final int AUTHENTICATORS =
            BiometricManager.Authenticators.BIOMETRIC_STRONG
                    | BiometricManager.Authenticators.DEVICE_CREDENTIAL;

    /** Reports whether a usable biometric (or device credential) is enrolled on this device. */
    @PluginMethod
    public void isAvailable(PluginCall call) {
        int status = BiometricManager.from(getContext()).canAuthenticate(AUTHENTICATORS);
        JSObject ret = new JSObject();
        ret.put("available", status == BiometricManager.BIOMETRIC_SUCCESS);
        ret.put("status", status);
        call.resolve(ret);
    }

    /** Shows the system biometric prompt and resolves after a successful authentication. */
    @PluginMethod
    public void authenticate(final PluginCall call) {
        final FragmentActivity activity = getActivity();
        if (activity == null) {
            call.reject("No foreground activity is available for the biometric prompt.");
            return;
        }

        final String title = call.getString("title", "Wealthbridge sign-in");
        final String subtitle = call.getString("subtitle", "Confirm your identity to continue");

        final BiometricPrompt.PromptInfo promptInfo = new BiometricPrompt.PromptInfo.Builder()
                .setTitle(title)
                .setSubtitle(subtitle)
                .setAllowedAuthenticators(AUTHENTICATORS)
                .build();

        activity.runOnUiThread(new Runnable() {
            @Override
            public void run() {
                Executor executor = ContextCompat.getMainExecutor(activity);
                BiometricPrompt prompt = new BiometricPrompt(activity, executor,
                        new BiometricPrompt.AuthenticationCallback() {
                            @Override
                            public void onAuthenticationSucceeded(@NonNull BiometricPrompt.AuthenticationResult result) {
                                JSObject ret = new JSObject();
                                ret.put("verified", true);
                                call.resolve(ret);
                            }

                            @Override
                            public void onAuthenticationError(int errorCode, @NonNull CharSequence errString) {
                                call.reject(String.valueOf(errString), String.valueOf(errorCode));
                            }

                            @Override
                            public void onAuthenticationFailed() {
                                // A single non-matching attempt: the prompt stays open, so we
                                // neither resolve nor reject — we wait for success or a hard error.
                            }
                        });
                prompt.authenticate(promptInfo);
            }
        });
    }

    /** Reads a secret previously sealed in the Keystore-backed vault. */
    @PluginMethod
    public void getSecret(PluginCall call) {
        String key = call.getString("key");
        if (key == null) {
            call.reject("A 'key' is required.");
            return;
        }
        try {
            String value = vault(getContext()).getString(key, null);
            JSObject ret = new JSObject();
            ret.put("value", value);
            call.resolve(ret);
        } catch (Exception e) {
            call.reject("Could not read secure storage: " + e.getMessage());
        }
    }

    /** Seals a secret in the Keystore-backed vault. */
    @PluginMethod
    public void setSecret(PluginCall call) {
        String key = call.getString("key");
        String value = call.getString("value");
        if (key == null || value == null) {
            call.reject("Both 'key' and 'value' are required.");
            return;
        }
        try {
            vault(getContext()).edit().putString(key, value).apply();
            JSObject ret = new JSObject();
            ret.put("saved", true);
            call.resolve(ret);
        } catch (Exception e) {
            call.reject("Could not write secure storage: " + e.getMessage());
        }
    }

    /** Removes a secret from the vault. */
    @PluginMethod
    public void deleteSecret(PluginCall call) {
        String key = call.getString("key");
        if (key == null) {
            call.reject("A 'key' is required.");
            return;
        }
        try {
            vault(getContext()).edit().remove(key).apply();
            JSObject ret = new JSObject();
            ret.put("deleted", true);
            call.resolve(ret);
        } catch (Exception e) {
            call.reject("Could not clear secure storage: " + e.getMessage());
        }
    }

    /**
     * Returns the Keystore-backed encrypted preferences store. The {@link MasterKey}
     * is generated by, and held inside, the Android Keystore.
     */
    private SharedPreferences vault(Context ctx) throws Exception {
        MasterKey masterKey = new MasterKey.Builder(ctx)
                .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
                .build();
        return EncryptedSharedPreferences.create(
                ctx,
                VAULT_FILE,
                masterKey,
                EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
                EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM);
    }
}
