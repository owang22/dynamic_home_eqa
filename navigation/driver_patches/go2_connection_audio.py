# Copyright (c) 2024, RoboVerse community
# SPDX-License-Identifier: BSD-3-Clause

"""
Full Go2 WebRTC connection implementation with clean architecture.
Handles WebRTC peer connection and data channel communication with Go2 robot.
Originally forked from https://github.com/tfoldi/go2-webrtc and 
https://github.com/legion1581/go2_webrtc_connect
Big thanks to @tfoldi (Földi Tamás) and @legion1581 (The RoboVerse Discord Group)
"""

import asyncio
import json
import logging
import base64
import os
import time
from typing import Callable, Optional, Any, Dict, Union
from aiortc import RTCPeerConnection, RTCSessionDescription, MediaStreamTrack

from .crypto.encryption import CryptoUtils, ValidationCrypto, PathCalculator, EncryptionError
from .http_client import HttpClient, WebRTCHttpError
from .data_decoder import WebRTCDataDecoder, DataDecodingError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

logger = logging.getLogger(__name__)


class Go2ConnectionError(Exception):
    """Custom exception for Go2 connection errors"""
    pass


class Go2Connection:
    """Full WebRTC connection to Go2 robot with encryption and proper signaling"""
    
    def __init__(
        self,
        robot_ip: str,
        robot_num: int,
        token: str = "",
        on_validated: Optional[Callable] = None,
        on_message: Optional[Callable] = None,
        on_open: Optional[Callable] = None,
        on_video_frame: Optional[Callable] = None,
        decode_lidar: bool = True,
    ):
        self.pc = RTCPeerConnection()
        self.robot_ip = robot_ip
        self.robot_num = str(robot_num)
        self.token = token
        self.robot_validation = "PENDING"
        self.validation_result = "PENDING"
        
        # Callbacks
        self.on_validated = on_validated
        self.on_message = on_message
        self.on_open = on_open
        self.on_video_frame = on_video_frame
        self.decode_lidar = decode_lidar
        
        # Initialize components
        self.http_client = HttpClient(timeout=10.0)
        self.data_decoder = WebRTCDataDecoder(enable_lidar_decoding=decode_lidar)
        
        # Setup data channel
        self.data_channel = self.pc.createDataChannel("data", id=0)
        self.data_channel.on("open", self.on_data_channel_open)
        self.data_channel.on("message", self.on_data_channel_message)
        
        # Setup peer connection events
        self.pc.on("track", self.on_track)
        self.pc.on("connectionstatechange", self.on_connection_state_change)
        
        # Add video transceiver if video callback provided
        if self.on_video_frame:
            self.pc.addTransceiver("video", direction="recvonly")

        # Z690 2026-11-30 (Oliver OK): also receive the dog's microphone and publish it as
        # /go2/audio (go2_interfaces/AudioData: time_frame = unix ns of the first sample,
        # data = 48 kHz mono s16le PCM, ~0.1 s per message). Kill switch: create
        # /root/go2_audio_off in the container (or GO2_AUDIO=0) and restart the driver.
        # Every audio step is wrapped so a failure only stops audio, never video/data/control.
        self.audio_enabled = audio_wanted()
        if self.audio_enabled:
            try:
                self.pc.addTransceiver("audio", direction="recvonly")
            except Exception as e:
                logger.error(f"Audio transceiver not added, audio disabled: {e}")
                self.audio_enabled = False
    
    def on_connection_state_change(self) -> None:
        """Handle peer connection state changes"""
        logger.info(f"Connection state is {self.pc.connectionState}")
        
        # Note: Validation is handled after successful WebRTC connection
        # in the original implementation, not here
    
    def on_data_channel_open(self) -> None:
        """Handle data channel open event"""
        logger.info("Data channel is open")
        
        # Force data channel to open state if needed (workaround)
        if self.data_channel.readyState != "open":
            self.data_channel._setReadyState("open")
        
        if self.on_open:
            self.on_open()
    
    def on_data_channel_message(self, message: Union[str, bytes]) -> None:
        """Handle incoming data channel messages"""
        try:
            logger.debug(f"Received message: {message}")
            
            # Ensure data channel is marked as open
            if self.data_channel.readyState != "open":
                self.data_channel._setReadyState("open")
            
            msgobj = None
            
            if isinstance(message, str):
                # Text message - likely JSON
                try:
                    msgobj = json.loads(message)
                    if msgobj.get("type") == "validation":
                        self.validate_robot_conn(msgobj)
                except json.JSONDecodeError:
                    logger.warning("Failed to decode JSON message")
                    
            elif isinstance(message, bytes):
                # Binary message - likely compressed data
                msgobj = legacy_deal_array_buffer(message, perform_decode=self.decode_lidar)
            
            # Forward message to callback
            if self.on_message:
                self.on_message(message, msgobj, self.robot_num)
                
        except Exception as e:
            logger.error(f"Error processing data channel message: {e}")
    
    async def on_track(self, track: MediaStreamTrack) -> None:
        """Handle incoming media tracks (video)"""
        logger.info(f"Receiving {track.kind}")

        if track.kind == "audio":
            if self.audio_enabled:
                await audio_loop(track)
            return

        if track.kind == "video" and self.on_video_frame:
            try:
                await self.on_video_frame(track, self.robot_num)
            except Exception as e:
                logger.error(f"Error in video frame callback: {e}")
    
    def validate_robot_conn(self, message: Dict[str, Any]) -> None:
        """Handle robot validation response"""
        try:
            if message.get("data") == "Validation Ok.":
                # Turn on video
                self.publish("", "on", "vid")
                if getattr(self, "audio_enabled", False):
                    self.publish("", "on", "aud")
                
                self.validation_result = "SUCCESS"
                self.robot_validation = "OK"
                
                if self.on_validated:
                    self.on_validated(self.robot_num)
                    
                logger.info("Robot validation successful")
            else:
                # Send encrypted validation response
                validation_key = message.get("data", "")
                encrypted_key = ValidationCrypto.encrypt_key(validation_key)
                self.publish("", encrypted_key, "validation")
                
        except Exception as e:
            logger.error(f"Error in robot validation: {e}")
    
    def publish(self, topic: str, data: Any, msg_type: str = "msg") -> None:
        """
        Publish message to data channel.
        
        Args:
            topic: Message topic
            data: Message data  
            msg_type: Message type
        """
        try:
            if self.data_channel.readyState != "open":
                logger.warning(f"Data channel is not open. State is {self.data_channel.readyState}")
                return
            
            payload = {
                "type": msg_type,
                "topic": topic,
                "data": data
            }
            
            payload_str = json.dumps(payload)
            logger.info(f"-> Sending message {payload_str}")
            self.data_channel.send(payload_str)
            
        except Exception as e:
            logger.error(f"Failed to publish message: {e}")
    
    async def disableTrafficSaving(self, switch: bool) -> bool:
        """
        Disable traffic saving mode for better data transmission.
        Should be turned on when subscribed to ulidar topic.
        
        Args:
            switch: True to disable traffic saving, False to enable
            
        Returns:
            True if successful
        """
        try:
            data = {
                "req_type": "disable_traffic_saving",
                "instruction": "on" if switch else "off"
            }
            
            self.publish("", data, "rtc_inner_req")
            logger.info(f"DisableTrafficSaving: {data['instruction']}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to set traffic saving: {e}")
            return False

    #decrypt RSA key from firmware version >=1.1.8
    def decrypt_con_notify_data(self, encrypted_b64: str) -> str:
        key = bytes([232, 86, 130, 189, 22, 84, 155, 0, 142, 4, 166, 104, 43, 179, 235, 227])
        data = base64.b64decode(encrypted_b64)
        if len(data) < 28:
            raise ValueError("Decryption failed: input data too short")
        tag = data[-16:]
        nonce = data[-28:-16]
        ciphertext = data[:-28]
        
        aesgcm = AESGCM(key) 
        plaintext = aesgcm.decrypt(nonce, ciphertext + tag, None)
        return plaintext.decode('utf-8')
	 

    async def connect(self) -> None:
        """Establish WebRTC connection to robot with full encryption"""
        try:
            logger.info("Trying to send SDP using full encrypted method...")
            
            # Step 1: Create WebRTC offer
            offer = await self.pc.createOffer()
            await self.pc.setLocalDescription(offer)
            
            sdp_offer = self.pc.localDescription
            sdp_offer_json = {
                "id": "STA_localNetwork",
                "sdp": sdp_offer.sdp,
                "type": sdp_offer.type,
                "token": self.token
            }
            
            new_sdp = json.dumps(sdp_offer_json)
            
            # Step 2: Get robot's public key
            try:
                response = self.http_client.get_robot_public_key(self.robot_ip)
                if not response:
                    raise Go2ConnectionError("Failed to get public key response")
                
                # Decode the response text from base64
                decoded_response = base64.b64decode(response.text).decode('utf-8')
                decoded_json = json.loads(decoded_response)
                
                # Extract the 'data1' and 'data2' fields from the JSON
                data1 = decoded_json.get('data1')
                data2 = decoded_json.get('data2')
                if not data1:
                    raise Go2ConnectionError("No data1 field in public key response")

                if data2 == 2:
                    data1 = self.decrypt_con_notify_data(data1)
                # Extract the public key from 'data1'
                public_key_pem = data1[10:len(data1)-10]
                path_ending = PathCalculator.calc_local_path_ending(data1)
                
                logger.info(f"Extracted path ending: {path_ending}")
                
            except (WebRTCHttpError, EncryptionError) as e:
                raise Go2ConnectionError(f"Failed to get robot public key: {e}")
            
            # Step 3: Encrypt and send SDP
            try:
                # Generate AES key
                aes_key = CryptoUtils.generate_aes_key()
                
                # Load Public Key
                public_key = CryptoUtils.rsa_load_public_key(public_key_pem)
                
                # Encrypt the SDP and AES key
                encrypted_body = {
                    "data1": CryptoUtils.aes_encrypt(new_sdp, aes_key),
                    "data2": CryptoUtils.rsa_encrypt(aes_key, public_key),
                }
                
                # Send the encrypted data
                response = self.http_client.send_encrypted_sdp(
                    self.robot_ip, path_ending, encrypted_body
                )
                
                if not response:
                    raise Go2ConnectionError("Failed to send encrypted SDP")
                
                # Decrypt the response
                decrypted_response = CryptoUtils.aes_decrypt(response.text, aes_key)
                peer_answer = json.loads(decrypted_response)
                
                # Set remote description
                answer = RTCSessionDescription(
                    sdp=peer_answer['sdp'], 
                    type=peer_answer['type']
                )
                await self.pc.setRemoteDescription(answer)
                
                logger.info(f"Successfully established WebRTC connection to robot {self.robot_num}")
                
            except (WebRTCHttpError, EncryptionError) as e:
                raise Go2ConnectionError(f"Failed to complete encrypted handshake: {e}")
            
        except Go2ConnectionError:
            raise
        except Exception as e:
            raise Go2ConnectionError(f"Unexpected error during connection: {e}")
    
    async def disconnect(self) -> None:
        """Close WebRTC connection and cleanup resources"""
        try:
            # Close peer connection
            await self.pc.close()
            
            # Close HTTP client
            self.http_client.close()
            
            logger.info(f"Disconnected from robot {self.robot_num}")
            
        except Exception as e:
            logger.error(f"Error disconnecting: {e}")
    
    def __del__(self):
        """Cleanup on object destruction"""
        try:
            if hasattr(self, 'http_client'):
                self.http_client.close()
        except:
            pass


# ---- Z690 audio (2026-11-30) ----
AUDIO_TOPIC = "/go2/audio"
AUDIO_RATE = 48000
AUDIO_CHUNK_S = 0.1
_audio_pub = None


def audio_wanted() -> bool:
    if os.environ.get("GO2_AUDIO", "1") == "0" or os.path.exists("/root/go2_audio_off"):
        logger.info("Audio off (kill switch)")
        return False
    return True


def _audio_publisher():
    global _audio_pub
    if _audio_pub is None:
        import rclpy
        from go2_interfaces.msg import AudioData
        node = rclpy.create_node("go2_audio_pub")  # publish only, never spun
        _audio_pub = (node.create_publisher(AudioData, AUDIO_TOPIC, 10), AudioData)
    return _audio_pub


def _to_mono_s16(frame):
    import numpy as np
    a = frame.to_ndarray()
    ch = len(frame.layout.channels)
    if frame.format.is_planar:
        a = a.reshape(ch, -1).T
    else:
        a = a.reshape(-1, ch)
    if a.dtype != np.int16:  # float formats: scale to s16
        a = np.clip(a * 32767.0, -32768, 32767) if a.dtype.kind == "f" else a
    m = a.astype(np.int32).mean(axis=1) if ch > 1 else a[:, 0]
    if frame.sample_rate != AUDIO_RATE:
        n = int(round(len(m) * AUDIO_RATE / frame.sample_rate))
        m = np.interp(np.linspace(0, len(m) - 1, n), np.arange(len(m)), m)
    return np.asarray(m).astype(np.int16)


async def audio_loop(track) -> None:
    """Drain the audio track forever (an undrained track would grow aiortc's queue)."""
    buf, t0, n, warned, sent = [], None, 0, False, 0
    while True:
        try:
            frame = await track.recv()
        except Exception as e:  # track ended (disconnect): just stop
            logger.info(f"Audio track ended: {e}")
            return
        try:
            pcm = _to_mono_s16(frame)
            if t0 is None:
                t0 = time.time() - len(pcm) / AUDIO_RATE
            buf.append(pcm.tobytes()); n += len(pcm)
            if n >= AUDIO_RATE * AUDIO_CHUNK_S:
                pub, AudioData = _audio_publisher()
                msg = AudioData()
                msg.time_frame = int(t0 * 1e9)
                msg.data = b"".join(buf)
                pub.publish(msg)
                sent += 1
                if sent == 1:
                    logger.info(f"Audio publishing on {AUDIO_TOPIC}: {frame.sample_rate} Hz "
                                f"{len(frame.layout.channels)} ch {frame.format.name} -> 48 kHz mono s16")
                buf, t0, n = [], None, 0
        except Exception as e:  # never let audio hurt the driver; keep draining
            if not warned:
                logger.error(f"Audio frame dropped ({e}); continuing to drain")
                warned = True
            buf, t0, n = [], None, 0


# Static methods for backward compatibility
Go2Connection.hex_to_base64 = ValidationCrypto.hex_to_base64
Go2Connection.encrypt_key = ValidationCrypto.encrypt_key
Go2Connection.encrypt_by_md5 = ValidationCrypto.encrypt_by_md5

# Use the legacy deal_array_buffer function for full compatibility
from .data_decoder import deal_array_buffer as legacy_deal_array_buffer
Go2Connection.deal_array_buffer = staticmethod(legacy_deal_array_buffer) 
