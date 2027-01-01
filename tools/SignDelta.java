import java.io.*;
import java.nio.file.*;
import java.security.*;

/** Sign a trusted publisher-built payload with the RSA key used to sign the APK. */
public final class SignDelta {
    public static void main(String[] args) throws Exception {
        if (args.length != 4) throw new IllegalArgumentException("payload keystore alias output.sydp");
        Path payload = Path.of(args[0]);
        String password = System.getenv("SANYU_STORE_PASSWORD");
        KeyStore store = KeyStore.getInstance(new File(args[1]), password.toCharArray());
        Signature signature = Signature.getInstance("SHA256withRSA");
        signature.initSign((PrivateKey)store.getKey(args[2],
            System.getenv().getOrDefault("SANYU_KEY_PASSWORD", password).toCharArray()));
        byte[] data = Files.readAllBytes(payload);
        signature.update(data);
        byte[] sig = signature.sign();
        try (DataOutputStream out = new DataOutputStream(Files.newOutputStream(Path.of(args[3]), StandardOpenOption.CREATE_NEW))) {
            out.writeInt(sig.length);
            out.write(sig);
            out.write(data);
        }
    }
}
