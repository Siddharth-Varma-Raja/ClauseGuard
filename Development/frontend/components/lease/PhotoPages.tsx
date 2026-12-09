"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { PDFDocument } from "pdf-lib";
import { Camera, ChevronDown, CircleAlert, ChevronLeft, ChevronRight, ChevronUp, ImagePlus, Images, Loader2, RefreshCw, ScanLine, Trash2, X, ZoomIn, ZoomOut } from "lucide-react";

const MAX_PAGES = 30;
const MAX_SIDE = 1800;

export type Photo = { id: string; file: File; url: string };

export function toPhotos(files: FileList | File[]) {
    return Array.from(files)
        .filter((file) => file.type.startsWith("image/"))
        .map((file) => ({ id: `${file.name}-${file.lastModified}-${Math.random()}`, file, url: URL.createObjectURL(file) }));
}

async function shrink(file: File) {
    const image = await createImageBitmap(file);
    const scale = Math.min(1, MAX_SIDE / Math.max(image.width, image.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(image.width * scale);
    canvas.height = Math.round(image.height * scale);
    canvas.getContext("2d")!.drawImage(image, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise<Blob>((resolve) => canvas.toBlob((b) => resolve(b!), "image/jpeg", 0.8));
    return { bytes: await blob.arrayBuffer(), width: canvas.width, height: canvas.height };
}

async function photosToPdf(photos: Photo[]) {
    const pdf = await PDFDocument.create();
    for (const photo of photos) {
        const { bytes, width, height } = await shrink(photo.file);
        const image = await pdf.embedJpg(bytes);
        const page = pdf.addPage([595, (595 * height) / width]);
        page.drawImage(image, { x: 0, y: 0, width: page.getWidth(), height: page.getHeight() });
    }
    const data = await pdf.save();
    return new File([data as BlobPart], "lease-photos.pdf", { type: "application/pdf" });
}

export default function PhotoPages({
    photos,
    onChange,
    onUpload,
    onCancel,
    uploadError = "",
}: {
    uploadError?: string;
    photos: Photo[];
    onChange: (photos: Photo[]) => void;
    onUpload: (file: File) => void;
    onCancel: () => void;
}) {
    const galleryRef = useRef<HTMLInputElement>(null);
    const cameraRef = useRef<HTMLInputElement>(null);
    const [building, setBuilding] = useState(false);
    const [error, setError] = useState("");
    const [selected, setSelected] = useState(0);
    const current = Math.min(selected, photos.length - 1);
    const [viewing, setViewing] = useState(false);
    const [zoomed, setZoomed] = useState(false);
    const retakeRef = useRef<HTMLInputElement>(null);

    useEffect(() => {
        if (!viewing) return;
        function onKey(event: KeyboardEvent) {
            if (event.key === "Escape") setViewing(false);
            if (event.key === "ArrowLeft") setSelected((i) => Math.max(0, i - 1));
            if (event.key === "ArrowRight") setSelected((i) => Math.min(photos.length - 1, i + 1));
        }
        document.addEventListener("keydown", onKey);
        document.body.style.overflow = "hidden";
        return () => {
            document.removeEventListener("keydown", onKey);
            document.body.style.overflow = "";
        };
    }, [viewing, photos.length]);

    function open(index: number) {
        setSelected(index);
        setZoomed(false);
        if (!window.matchMedia("(min-width: 1024px)").matches) setViewing(true);
    }

    function go(index: number) {
        setSelected(index);
        setZoomed(false);
    }

    function replace(files: FileList | null) {
        const [photo] = toPhotos(files ?? []);
        if (!photo) return;
        URL.revokeObjectURL(photos[current].url);
        onChange(photos.map((p, i) => (i === current ? photo : p)));
        setZoomed(false);
    }

    function add(files: FileList | null) {
        if (!files) return;
        const next = [...photos, ...toPhotos(files)].slice(0, MAX_PAGES);
        setError(photos.length + files.length > MAX_PAGES ? `You can add up to ${MAX_PAGES} pages.` : "");
        onChange(next);
    }

    function move(index: number, by: number) {
        const next = [...photos];
        [next[index], next[index + by]] = [next[index + by], next[index]];
        onChange(next);
        if (selected === index) setSelected(index + by);
    }

    function remove(index: number) {
        URL.revokeObjectURL(photos[index].url);
        const next = photos.filter((_, i) => i !== index);
        onChange(next);
        if (!next.length) setViewing(false);
    }

    async function check() {
        setBuilding(true);
        setError("");
        try {
            onUpload(await photosToPdf(photos));
        } catch (err) {
            console.error("[photos] failed", err);
            setError("We couldn't read one of these photos. Try taking it again as a JPG.");
            setBuilding(false);
        }
    }

    return (
        <section aria-label="Your lease photos" className="mx-auto mt-6 max-w-5xl animate-fade-up overflow-hidden rounded-3xl border border-line bg-white shadow-soft sm:mt-7">
            <div className="flex items-center justify-between gap-3 border-b border-line px-4 py-4 sm:px-6">
                <div className="flex min-w-0 items-center gap-3">
                    <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-brand-soft text-brand">
                        <Images size={19} aria-hidden />
                    </span>
                    <div className="min-w-0">
                        <h2 className="font-display text-lg font-semibold text-brand-dark sm:text-xl">Your lease photos</h2>
                        <p className="text-sm text-mute">
                            {photos.length ? `${photos.length} ${photos.length === 1 ? "page" : "pages"}` : "No pages yet"}
                            {photos.length > 0 && <span className="max-sm:hidden"> · check the order before you start</span>}
                        </p>
                    </div>
                </div>
                <button type="button" onClick={onCancel} className="min-h-11 shrink-0 cursor-pointer rounded-full px-3 text-sm font-semibold text-mute hover:bg-surface hover:text-ink">
                    Start again
                </button>
            </div>

            {photos.length === 0 ? (
                <div className="flex flex-col items-center px-6 py-12 text-center">
                    <span className="grid size-14 place-items-center rounded-2xl bg-brand-soft text-brand">
                        <Camera size={26} aria-hidden />
                    </span>
                    <h3 className="mt-4 font-display text-xl font-semibold text-brand-dark">Add your lease pages</h3>
                    <p className="mt-1 max-w-sm text-mute">Take a photo of each page, or choose photos you already have.</p>
                    <div data-tour="photo-add" className="mt-6 grid w-full max-w-sm gap-2 sm:flex sm:w-auto sm:max-w-none">
                        <button type="button" onClick={() => cameraRef.current?.click()} className="inline-flex min-h-12 cursor-pointer items-center justify-center gap-2 rounded-full bg-brand-dark px-6 font-semibold text-white transition hover:bg-brand active:scale-95 lg:hidden">
                            <Camera size={17} aria-hidden />
                            Take photo
                        </button>
                        <button type="button" onClick={() => galleryRef.current?.click()} className="inline-flex min-h-12 cursor-pointer items-center justify-center gap-2 rounded-full border border-line px-6 font-semibold text-brand-dark transition hover:bg-surface active:scale-95 lg:border-0 lg:bg-brand-dark lg:text-white lg:hover:bg-brand">
                            <ImagePlus size={17} aria-hidden />
                            Choose photos
                        </button>
                    </div>
                </div>
            ) : (
                <div className="lg:grid lg:grid-cols-[minmax(0,1fr)_22rem]">
                    <div data-tour="photo-preview" className="hidden flex-col items-center border-r border-line bg-surface p-6 lg:flex">
                        <button type="button" onClick={() => setViewing(true)} title="Open larger" className="group relative cursor-zoom-in">
                            {/* eslint-disable-next-line @next/next/no-img-element */}
                            <img src={photos[current].url} alt={`Page ${current + 1} preview`} className="h-[26rem] w-auto rounded-lg bg-white object-contain shadow-[0_12px_30px_rgb(11_58_66/0.18)]" />
                            <span className="absolute bottom-3 right-3 grid size-9 place-items-center rounded-full bg-white text-brand-dark opacity-0 shadow-soft transition group-hover:opacity-100">
                                <ZoomIn size={17} />
                            </span>
                        </button>
                        <div className="mt-4 flex items-center gap-3 text-sm text-mute">
                            <button type="button" disabled={current === 0} onClick={() => setSelected(current - 1)} aria-label="Previous page" className="grid size-9 cursor-pointer place-items-center rounded-full border border-line bg-white text-brand-dark disabled:cursor-default disabled:opacity-30">
                                <ChevronLeft size={17} />
                            </button>
                            Page <b className="font-semibold text-ink">{current + 1}</b> of {photos.length}
                            <button type="button" disabled={current === photos.length - 1} onClick={() => setSelected(current + 1)} aria-label="Next page" className="grid size-9 cursor-pointer place-items-center rounded-full border border-line bg-white text-brand-dark disabled:cursor-default disabled:opacity-30">
                                <ChevronRight size={17} />
                            </button>
                        </div>
                    </div>

                    <div className="flex flex-col">
                        <ol data-tour="photo-pages" className="max-h-[38vh] divide-y divide-line overflow-y-auto overscroll-contain lg:h-[29.5rem] lg:max-h-none">
                            {photos.map((photo, index) => (
                                <li
                                    key={photo.id}
                                    className={`flex items-center gap-3 px-4 py-2.5 transition-colors sm:px-5 ${index === current ? "lg:bg-brand-soft" : ""}`}
                                >
                                    <button type="button" onClick={() => open(index)} aria-label={`View page ${index + 1}`} className="flex min-w-0 flex-1 cursor-pointer items-center gap-3 text-left">
                                        <img src={photo.url} alt="" className="h-14 w-11 shrink-0 rounded-md border border-line object-cover" />
                                        <span className="min-w-0">
                                            <span className="block text-sm font-semibold text-ink">Page {index + 1}</span>
                                            <span className="block truncate text-xs text-mute">
                                                {photo.file.name} · {(photo.file.size / 1024 / 1024).toFixed(1)} MB
                                            </span>
                                        </span>
                                    </button>
                                    <div className="flex shrink-0 items-center">
                                        <button type="button" disabled={index === 0} onClick={() => move(index, -1)} aria-label={`Move page ${index + 1} up`} className="grid size-11 cursor-pointer place-items-center rounded-full text-brand-dark hover:bg-white disabled:cursor-default disabled:opacity-25">
                                            <ChevronUp size={18} />
                                        </button>
                                        <button type="button" disabled={index === photos.length - 1} onClick={() => move(index, 1)} aria-label={`Move page ${index + 1} down`} className="grid size-11 cursor-pointer place-items-center rounded-full text-brand-dark hover:bg-white disabled:cursor-default disabled:opacity-25">
                                            <ChevronDown size={18} />
                                        </button>
                                        <button type="button" onClick={() => remove(index)} aria-label={`Remove page ${index + 1}`} className="grid size-11 cursor-pointer place-items-center rounded-full text-mute hover:bg-bad-bg hover:text-bad">
                                            <Trash2 size={16} />
                                        </button>
                                    </div>
                                </li>
                            ))}
                        </ol>

                        {photos.length < MAX_PAGES && (
                            <div data-tour="photo-add" className="grid grid-cols-2 gap-2 border-t border-line px-4 py-3 sm:px-5 lg:grid-cols-1">
                                <button type="button" onClick={() => cameraRef.current?.click()} className="inline-flex min-h-11 cursor-pointer items-center justify-center gap-2 rounded-full border border-line text-sm font-semibold text-brand-dark hover:bg-surface lg:hidden">
                                    <Camera size={16} aria-hidden />
                                    Take photo
                                </button>
                                <button type="button" onClick={() => galleryRef.current?.click()} className="inline-flex min-h-11 cursor-pointer items-center justify-center gap-2 rounded-full border border-line text-sm font-semibold text-brand-dark hover:bg-surface">
                                    <ImagePlus size={16} aria-hidden />
                                    Add pages
                                </button>
                            </div>
                        )}
                    </div>
                </div>

            )}

            {(error || uploadError) && (
                <p role="alert" className="mx-4 my-3 flex items-start gap-2 rounded-xl bg-bad-bg px-4 py-3 text-sm font-medium text-bad sm:mx-6">
                    <CircleAlert size={17} className="mt-0.5 shrink-0" aria-hidden />
                    {error || uploadError}
                </p>
            )}

            <div className="flex flex-col gap-3 border-t border-line bg-surface/60 px-4 py-4 sm:flex-row sm:items-center sm:justify-between sm:px-6">
                <p className="flex items-center justify-center gap-2 text-sm text-mute sm:justify-start">
                    <ScanLine size={16} className="shrink-0 text-brand" aria-hidden />
                    Use clear photos of each whole page.
                </p>
                <button
                    type="button"
                    data-tour="photo-check"
                    onClick={check}
                    disabled={building || photos.length === 0}
                    className="inline-flex min-h-12 w-full shrink-0 cursor-pointer items-center justify-center gap-2 rounded-full bg-brand-dark px-6 font-semibold text-white transition hover:bg-brand active:scale-95 disabled:cursor-not-allowed disabled:opacity-50 sm:w-auto"
                >
                    {building && <Loader2 size={17} className="animate-spin" />}
                    {building ? "Preparing pages…" : photos.length ? `Check my lease · ${photos.length} ${photos.length === 1 ? "page" : "pages"}` : "Check my lease"}
                </button>
            </div>

            {viewing && photos.length > 0 && createPortal(
                <div role="dialog" aria-modal="true" aria-label={`Page ${current + 1} of ${photos.length}`} className="fixed inset-0 z-[80] flex animate-fade-in flex-col bg-[#0c1d21] text-white">
                    <div className="flex items-center justify-between px-4 py-3">
                        <p className="text-sm font-semibold">
                            Page {current + 1} of {photos.length}
                        </p>
                        <button type="button" onClick={() => setViewing(false)} aria-label="Close" className="grid size-11 cursor-pointer place-items-center rounded-full hover:bg-white/10">
                            <X size={22} />
                        </button>
                    </div>

                    <div className={`flex min-h-0 flex-1 overflow-auto ${zoomed ? "" : "items-center justify-center p-4"}`}>
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                            src={photos[current].url}
                            alt={`Page ${current + 1}`}
                            onDoubleClick={() => setZoomed(!zoomed)}
                            className={zoomed ? "w-[220%] max-w-none cursor-zoom-out lg:w-[140%]" : "max-h-full max-w-full cursor-zoom-in rounded-md object-contain"}
                        />
                    </div>

                    <div className="flex items-center justify-between gap-2 px-3 pb-[max(1rem,env(safe-area-inset-bottom))] pt-3">
                        <button type="button" disabled={current === 0} onClick={() => go(current - 1)} aria-label="Previous page" className="grid size-11 cursor-pointer place-items-center rounded-full bg-white/10 disabled:cursor-default disabled:opacity-30">
                            <ChevronLeft size={20} />
                        </button>
                        <div className="flex gap-1">
                            <button type="button" onClick={() => setZoomed(!zoomed)} className="flex min-h-12 w-[4.5rem] cursor-pointer flex-col items-center justify-center gap-0.5 rounded-xl text-xs font-semibold hover:bg-white/10">
                                {zoomed ? <ZoomOut size={19} /> : <ZoomIn size={19} />}
                                {zoomed ? "Fit" : "Zoom"}
                            </button>
                            <button type="button" onClick={() => retakeRef.current?.click()} className="flex min-h-12 w-[4.5rem] cursor-pointer flex-col items-center justify-center gap-0.5 rounded-xl text-xs font-semibold hover:bg-white/10">
                                <RefreshCw size={19} />
                                Retake
                            </button>
                            <button type="button" onClick={() => remove(current)} className="flex min-h-12 w-[4.5rem] cursor-pointer flex-col items-center justify-center gap-0.5 rounded-xl text-xs font-semibold text-[#ffb4a9] hover:bg-white/10">
                                <Trash2 size={19} />
                                Remove
                            </button>
                        </div>
                        <button type="button" disabled={current === photos.length - 1} onClick={() => go(current + 1)} aria-label="Next page" className="grid size-11 cursor-pointer place-items-center rounded-full bg-white/10 disabled:cursor-default disabled:opacity-30">
                            <ChevronRight size={20} />
                        </button>
                    </div>
                </div>,
                document.body,
            )}

            <input ref={retakeRef} type="file" accept="image/*" capture="environment" onChange={(e) => { replace(e.target.files); e.target.value = ""; }} className="sr-only" />
            <input ref={galleryRef} type="file" accept="image/*" multiple onChange={(e) => { add(e.target.files); e.target.value = ""; }} className="sr-only" />
            <input ref={cameraRef} type="file" accept="image/*" capture="environment" onChange={(e) => { add(e.target.files); e.target.value = ""; }} className="sr-only" />
        </section>
    );
}