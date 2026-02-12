import React, { useEffect, useRef } from 'react';
import videojs from 'video.js';
import 'video.js/dist/video-js.css';

interface VideoJSPlayerProps {
    options: any; // video.js options
    onReady?: (player: any) => void;
}

export const VideoJSPlayer: React.FC<VideoJSPlayerProps> = ({ options, onReady }) => {
    const videoRef = useRef<HTMLDivElement | null>(null);
    const playerRef = useRef<any>(null);

    useEffect(() => {
        // Make sure Video.js player is only initialized once
        if (!playerRef.current) {
            // The Video.js player needs to be _inside_ the component el for React 18 Strict Mode. 
            const videoElement = document.createElement("video-js");
            videoElement.classList.add('vjs-big-play-centered');

            if (videoRef.current) {
                videoRef.current.appendChild(videoElement);

                const player = playerRef.current = videojs(videoElement, options, () => {
                    videojs.log('player is ready');
                    onReady && onReady(player);
                });
            }
        } else {
            // You can update player in the else block here if needed, for example:
            const player = playerRef.current;
            player.autoplay(options.autoplay);
            player.src(options.sources);
        }
    }, [options, onReady]);

    // Dispose the Video.js player when the functional component unmounts
    useEffect(() => {
        const player = playerRef.current;

        return () => {
            if (player && !player.isDisposed()) {
                player.dispose();
                playerRef.current = null;
            }
        };
    }, [playerRef]);

    return (
        <div data-vjs-player>
            <div ref={videoRef} className="w-full max-w-4xl mx-auto" />
            <style>{`
                .video-js {
                    width: 100%;
                    height: auto;
                    aspect-ratio: 16/9;
                    background-color: #000;
                    border-radius: 0.5rem;
                    overflow: hidden;
                }
                .video-js.vjs-audio-only-mode {
                     aspect-ratio: auto;
                     height: 80px;
                }
            `}</style>
        </div>
    );
};
