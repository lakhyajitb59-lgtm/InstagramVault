package com.instagramvault.app;
import android.content.*;
import android.net.Uri;
import android.provider.MediaStore;
import java.io.*;
import java.util.Locale;
public final class Gallery {
    private static Context context;
    public static void init(Context c) { context = c.getApplicationContext(); }
    public static void publish(String source, String category, String name) throws IOException {
        boolean video = name.toLowerCase(Locale.ROOT).endsWith(".mp4");
        String mime = video ? "video/mp4" : (name.toLowerCase(Locale.ROOT).endsWith(".png") ? "image/png" : "image/jpeg");
        if (!category.matches("Reels|Posts|Stories")) throw new IOException("Invalid category");
        ContentResolver resolver = context.getContentResolver();
        Uri collection = video ? MediaStore.Video.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY) : MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY);
        // Movies is a supported top-level path for video; Pictures for images.
        String path = (video ? "Movies/" : "Pictures/") + "Instagram Downloads/" + category + "/";
        ContentValues values = new ContentValues();
        values.put(MediaStore.MediaColumns.DISPLAY_NAME,name);
        values.put(MediaStore.MediaColumns.MIME_TYPE,mime);
        values.put(MediaStore.MediaColumns.RELATIVE_PATH,path);
        values.put(MediaStore.MediaColumns.IS_PENDING,1);
        Uri uri = resolver.insert(collection,values);
        if (uri == null) throw new IOException("Cannot create Gallery file");
        try {
            try (InputStream in = new FileInputStream(source); OutputStream out = resolver.openOutputStream(uri,"w")) {
                if (out == null) throw new IOException("Cannot open Gallery file");
                byte[] buf = new byte[65536]; int n; while ((n=in.read(buf)) != -1) out.write(buf,0,n);
            }
            values.clear(); values.put(MediaStore.MediaColumns.IS_PENDING,0);
            if (resolver.update(uri,values,null,null) != 1) throw new IOException("Cannot publish Gallery file");
        } catch (Exception e) { resolver.delete(uri,null,null); throw new IOException(e); }
    }
}
