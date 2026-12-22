package coop.wealthbridge.app;

import android.os.Bundle;

import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        // Register the first-party biometric plugin BEFORE super.onCreate so it is
        // available to the web layer as soon as the bridge is created.
        registerPlugin(WealthbridgeBiometricPlugin.class);
        registerPlugin(WealthbridgeUpdaterPlugin.class);
        super.onCreate(savedInstanceState);
    }
}
