import React, { useState, useEffect, useRef, useCallback } from 'react';
import '../App.css'

const Second = () => {
  // State management
  const [isConnected, setIsConnected] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [transcript, setTranscript] = useState('');
  const [sessionId, setSessionId] = useState('');
  const [error, setError] = useState('');
  const [actualSampleRate, setActualSampleRate] = useState(null);

  // Refs for persistent objects
  const wsRef = useRef(null);
  const audioContextRef = useRef(null);
  const processorRef = useRef(null);
  const streamRef = useRef(null);
  const audioBufferRef = useRef([]); // Buffer for accumulating audio data
  const bufferSizeRef = useRef(0);   // Target buffer size in samples

  // WebSocket connection
  const connect = useCallback(async () => {
    try {
      const ws = new WebSocket('ws://localhost:8080/ws/audio');
      
      ws.onopen = () => {
        console.log('Connected to WebSocket server');
        setIsConnected(true);
        setError('');
      };

      ws.onmessage = (event) => {
        const data = JSON.parse(event.data);
        console.log(data)
        
        switch (data.type) {
          case 'session-open':
            console.log('Transcription session opened:', data.id);
            setSessionId(data.id);
            break;
          case 'transcript':
            setTranscript(prev => prev + data.text + ' ');
            break;
          case 'error':
            console.error('Transcription error:', data.error);
            setError(data.error);
            break;
          default:
            break;
        }
      };

      ws.onclose = () => {
        console.log('WebSocket connection closed');
        setIsConnected(false);
      };

      ws.onerror = (error) => {
        console.error('WebSocket error:', error);
        setError('WebSocket connection failed');
        setIsConnected(false);
      };

      wsRef.current = ws;
    } catch (error) {
      console.error('Error connecting to WebSocket:', error);
      setError('Failed to connect to server');
    }
  }, []);

  // Resample audio to 16kHz if needed
  const resampleTo16kHz = useCallback((audioBuffer, sourceSampleRate) => {
    if (sourceSampleRate === 16000) {
      return audioBuffer;
    }

    const ratio = sourceSampleRate / 16000;
    const newLength = Math.round(audioBuffer.length / ratio);
    const result = new Float32Array(newLength);
    
    for (let i = 0; i < newLength; i++) {
      const sourceIndex = Math.round(i * ratio);
      result[i] = audioBuffer[sourceIndex] || 0;
    }
    
    return result;
  }, []);

  // Convert Float32Array to PCM16
  const convertToPCM16 = useCallback((float32Array) => {
    const buffer = new ArrayBuffer(float32Array.length * 2);
    const view = new DataView(buffer);
    
    for (let i = 0; i < float32Array.length; i++) {
      const sample = Math.max(-1, Math.min(1, float32Array[i]));
      view.setInt16(i * 2, sample * 0x7FFF, true);
    }
    
    return buffer;
  }, []);

  // Send buffered audio data
  const sendAudioChunk = useCallback((audioData) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      const pcmData = convertToPCM16(audioData);
      wsRef.current.send(pcmData);
    }
  }, [convertToPCM16]);

  // Setup ScriptProcessor with buffering
  const setupScriptProcessor = useCallback((source) => {
    const audioContext = audioContextRef.current;
    const processor = audioContext.createScriptProcessor(4096, 1, 1);
    
    // Calculate buffer size for ~100ms chunks at 16kHz
    const targetDurationMs = 30; // 100ms chunks
    const targetSampleRate = 16000;
    bufferSizeRef.current = Math.floor((targetDurationMs / 1000) * targetSampleRate);
    
    console.log(`Target buffer size: ${bufferSizeRef.current} samples (${targetDurationMs}ms at 16kHz)`);
    
    processor.onaudioprocess = (event) => {
      const inputBuffer = event.inputBuffer;
      const channelData = inputBuffer.getChannelData(0);
      
      // Resample to 16kHz
      const resampledData = resampleTo16kHz(channelData, audioContext.sampleRate);
      
      // Add to buffer
      audioBufferRef.current.push(...resampledData);
      
      // Send chunks when buffer is large enough
      while (audioBufferRef.current.length >= bufferSizeRef.current) {
        const chunk = audioBufferRef.current.splice(0, bufferSizeRef.current);
        const chunkArray = new Float32Array(chunk);
        sendAudioChunk(chunkArray);
      }
    };
    
    source.connect(processor);
    processor.connect(audioContext.destination);
    processorRef.current = processor;
  }, [convertToPCM16, resampleTo16kHz, sendAudioChunk]);

  // Setup audio processor
  const setupAudioProcessor = useCallback(async (source) => {
    setupScriptProcessor(source);
  }, [setupScriptProcessor]);

  // Start recording
  const startRecording = useCallback(async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
        }
      });

      const audioContext = new AudioContext();
      const source = audioContext.createMediaStreamSource(stream);
      
      audioContextRef.current = audioContext;
      streamRef.current = stream;
      
      // Reset audio buffer
      audioBufferRef.current = [];
      
      console.log('AudioContext sample rate:', audioContext.sampleRate);
      const track = stream.getAudioTracks()[0];
      const settings = track.getSettings();
      console.log('MediaStream settings:', settings);
      setActualSampleRate(audioContext.sampleRate);
      
      await setupAudioProcessor(source);
      
      setIsRecording(true);
      setError('');
      console.log('Recording started with buffering');
      
    } catch (error) {
      console.error('Error starting recording:', error);
      setError('Failed to start recording: ' + error.message);
    }
  }, [setupAudioProcessor]);

  // Stop recording
  const stopRecording = useCallback(() => {
    // Send any remaining buffered audio
    if (audioBufferRef.current.length > 0) {
      const remainingChunk = new Float32Array(audioBufferRef.current);
      sendAudioChunk(remainingChunk);
      audioBufferRef.current = [];
    }

    if (streamRef.current) {
      streamRef.current.getTracks().forEach(track => track.stop());
      streamRef.current = null;
    }

    if (audioContextRef.current) {
      audioContextRef.current.close();
      audioContextRef.current = null;
    }

    if (processorRef.current) {
      processorRef.current.disconnect();
      processorRef.current = null;
    }
    
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'stop' }));
    }
    
    setIsRecording(false);
    setActualSampleRate(null);
    console.log('Recording stopped');
  }, [sendAudioChunk]);

  // Disconnect WebSocket
  const disconnect = useCallback(() => {
    if (isRecording) {
      stopRecording();
    }
    
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
    
    setIsConnected(false);
    setSessionId('');
  }, [stopRecording]);

  // Clear transcript
  const clearTranscript = useCallback(() => {
    setTranscript('');
  }, []);

  const aiTurnOver = useCallback(()=>{
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({type : "ai"}));
    }
  },[])

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      console.log("Component unmounting...");
      disconnect();
    };
  }, [disconnect]);

  // Auto-connect on mount
  useEffect(() => {
    connect();
  }, [connect]);

  return (
    <div className="audio-streamer">
      <div className="controls">
        <div className="connection-status">
          <span className={`status-indicator ${isConnected ? 'connected' : 'disconnected'}`}>
            {isConnected ? '🟢 Connected' : '🔴 Disconnected'}
          </span>
          {sessionId && <span className="session-id">Session: {sessionId}</span>}
          {actualSampleRate && (
            <span className="sample-rate">
              Sample Rate: {actualSampleRate}Hz (Buffering: 100ms chunks)
            </span>
          )}
        </div>

        <div className="recording-controls">
          {!isConnected ? (
            <button onClick={connect} className="connect-btn">
              Connect to Server
            </button>
          ) : (
            <>
              <button 
                onClick={isRecording ? stopRecording : startRecording}
                className={`record-btn ${isRecording ? 'recording' : ''}`}
                disabled={!isConnected}
              >
                {isRecording ? '⏹️ Stop Recording' : '🎤 Start Recording'}
              </button>
              
              <button onClick={disconnect} className="disconnect-btn">
                Disconnect
              </button>
            </>
          )}
        </div>

        <div className="transcript-controls">
          <button onClick={clearTranscript} className="clear-btn">
            Clear Transcript
          </button>
        </div>

        <div className="transcript-controls">
          <button onClick={aiTurnOver} className="clear-btn">
            AI Done
          </button>
        </div>
      </div>

      {error && (
        <div className="error-message">
          ❌ {error}
        </div>
      )}

      <div className="transcript-container">
        <h3>Live Transcript:</h3>
        <div className="transcript-text">
          {transcript || (isRecording ? 'Listening...' : 'No transcript yet')}
        </div>
      </div>
    </div>
  );
};

export default Second;
