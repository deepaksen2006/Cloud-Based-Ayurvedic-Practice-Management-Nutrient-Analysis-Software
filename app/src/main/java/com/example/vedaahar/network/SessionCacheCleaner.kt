package com.example.vedaahar.network

import android.content.Context
import com.example.vedaahar.BuildConfig
import java.io.File
import java.security.MessageDigest

/** Private cache removal only. Public Downloads and server records are retained. */
object SessionCacheCleaner {
    fun clear(context:Context,access:String?) {
        val owner=PatientSession.keyFor(access,BuildConfig.AGENTIC_API_BASE_URL)
        val hash=owner?.let {MessageDigest.getInstance("SHA-256").digest(it.toByteArray()).joinToString(""){b->"%02x".format(b)}}
        val prefs=File(context.applicationInfo.dataDir,"shared_prefs")
        prefs.listFiles().orEmpty().filter {it.name.endsWith(".xml")}.forEach {file->
            val name=file.name.removeSuffix(".xml")
            if(Regex(".*_patient_[0-9a-f]{64}").matches(name) && (hash==null||name.endsWith("_patient_$hash")))
                context.getSharedPreferences(name,Context.MODE_PRIVATE).edit().clear().commit()
        }
        for(name in listOf("vedamrit_medical_documents","vedaahaar_onboarding"))
            context.getSharedPreferences(name,Context.MODE_PRIVATE).edit().clear().commit()
        for(base in listOf(context.noBackupFilesDir,context.cacheDir)) {
            for(name in listOf("patient_draft_reports","patient_approved_reports")) {
                val root=File(base,name)
                if(hash==null) erase(base,root) else erase(base,File(root,hash))
            }
        }
        for(name in listOf("medical_uploads","booking-pending")) erase(context.noBackupFilesDir,File(context.noBackupFilesDir,name))
        erase(context.cacheDir,File(context.cacheDir,"camera_documents"))
        erase(context.filesDir,File(context.filesDir,"medical_documents"))
    }
    private fun erase(base:File,target:File) {
        val prefix=base.canonicalPath+File.separator
        if(!target.canonicalPath.startsWith(prefix)) {target.delete();return}
        if(target.isDirectory) target.listFiles().orEmpty().forEach {erase(base,it)}
        target.delete()
    }
}
