package com.miscale.ble

import android.util.Log
import org.bouncycastle.crypto.engines.AESEngine
import org.bouncycastle.crypto.modes.CCMBlockCipher
import org.bouncycastle.crypto.params.AEADParameters
import org.bouncycastle.crypto.params.KeyParameter
import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * Decrypts MiBeacon v4/v5 encrypted payloads from Xiaomi devices.
 * Ported from Python s400_export.py
 */
class MiBeaconDecryptor(
    bindKeyHex: String,
    scaleMac: String
) {
    private val bindKey: ByteArray = bindKeyHex.hexToByteArray()
    private val scaleMacBytes: ByteArray = parseMacAddress(scaleMac)

    /**
     * Decrypt a MiBeacon service data payload.
     * Returns the decrypted object payload, or empty array if decryption fails.
     */
    fun decrypt(payload: ByteArray, sourceMac: String): ByteArray {
        if (payload.size < 5) return byteArrayOf()

        // Parse frame control (first 2 bytes, little-endian)
        val frctrl = (payload[0].toInt() and 0xFF) or ((payload[1].toInt() and 0xFF) shl 8)
        val frctrlObjectInclude = (frctrl shr 6) and 1
        val frctrlCapabilityInclude = (frctrl shr 5) and 1
        val frctrlMacInclude = (frctrl shr 4) and 1
        val frctrlIsEncrypted = (frctrl shr 3) and 1
        val frctrlVersion = frctrl shr 12

        var idx = 5

        // Extract or use configured MAC
        val xiaomiMac: ByteArray
        if (frctrlMacInclude != 0) {
            if (payload.size < idx + 6) return byteArrayOf()
            // MAC is stored reversed in frame
            xiaomiMac = payload.sliceArray(5 until 11).reversedArray()
            idx += 6
        } else {
            xiaomiMac = scaleMacBytes
        }

        // Skip capability bytes if present
        if (frctrlCapabilityInclude != 0) {
            if (payload.size < idx + 1) return byteArrayOf()
            val capabilityTypes = payload[idx].toInt() and 0xFF
            idx += 1
            if ((capabilityTypes and 0x20) != 0) {
                if (payload.size < idx + 1) return byteArrayOf()
                idx += 1
            }
        }

        // No object included
        if (frctrlObjectInclude == 0) return byteArrayOf()

        // Not encrypted - return raw object data
        if (frctrlIsEncrypted == 0) {
            return payload.sliceArray(idx until payload.size)
        }

        // Version check for encryption
        if (frctrlVersion <= 3) {
            Log.w(TAG, "MiBeacon legacy encryption (v2/v3) not supported")
            return byteArrayOf()
        }

        // Need at least 9 more bytes for encrypted payload (counter + mic)
        if (payload.size < idx + 9) return byteArrayOf()

        return decryptAesCcm(payload, xiaomiMac, idx)
    }

    /**
     * Decrypt AES-CCM encrypted MiBeacon payload.
     */
    private fun decryptAesCcm(payload: ByteArray, xiaomiMac: ByteArray, start: Int): ByteArray {
        // Build nonce: reversed MAC (6) + frame[2:5] (3) + frame[-7:-4] (3) = 12 bytes
        val nonce = ByteArray(12)
        xiaomiMac.reversedArray().copyInto(nonce, 0)
        payload.sliceArray(2 until 5).copyInto(nonce, 6)
        payload.sliceArray(payload.size - 7 until payload.size - 4).copyInto(nonce, 9)

        // Associated data
        val associatedData = byteArrayOf(0x11)

        // MIC (authentication tag) - last 4 bytes
        val mic = payload.sliceArray(payload.size - 4 until payload.size)

        // Encrypted payload (between start and counter)
        val encryptedPayload = payload.sliceArray(start until payload.size - 7)

        // Ciphertext = encrypted payload + MIC
        val ciphertext = encryptedPayload + mic

        return try {
            // Use BouncyCastle CCM
            val cipher = CCMBlockCipher.newInstance(AESEngine.newInstance())
            val params = AEADParameters(KeyParameter(bindKey), 32, nonce, associatedData) // 32 = 4 bytes * 8 bits
            cipher.init(false, params)

            val output = ByteArray(cipher.getOutputSize(ciphertext.size))
            var len = cipher.processBytes(ciphertext, 0, ciphertext.size, output, 0)
            len += cipher.doFinal(output, len)

            output.sliceArray(0 until len)
        } catch (e: Exception) {
            Log.w(TAG, "AES-CCM decryption failed: ${e.message}")
            byteArrayOf()
        }
    }

    companion object {
        private const val TAG = "MiBeaconDecryptor"

        private fun parseMacAddress(mac: String): ByteArray {
            return mac.split(":", "-")
                .map { it.toInt(16).toByte() }
                .toByteArray()
        }

        private fun String.hexToByteArray(): ByteArray {
            val hex = this.replace(" ", "").replace(":", "")
            return ByteArray(hex.length / 2) { i ->
                hex.substring(i * 2, i * 2 + 2).toInt(16).toByte()
            }
        }
    }
}
