import { Path, StyleSheet, Svg, Text, View, Polygon } from "@react-pdf/renderer";
import type { ReactNode } from "react";
import type { Clause, Status } from "@/lib/notice-types";
import { LABEL } from "../shared";
import { C, TONE, s } from "./theme";

export type PdfStyle = Parameters<typeof StyleSheet.create>[0][string];

export function P({ style, children }: { style?: PdfStyle | PdfStyle[]; children: ReactNode }) {
    return <Text style={[s.body, ...(Array.isArray(style) ? style : style ? [style] : [])]}>{children}</Text>;
}

export function money(cents: number | null) {
    return cents == null ? null : new Intl.NumberFormat("en-IE", { style: "currency", currency: "EUR", maximumFractionDigits: 0 }).format(cents / 100);
}

export function longDate(iso: string) {
    return new Date(iso.length === 10 ? `${iso}T00:00:00` : iso).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
}

export function dateTime(date: Date) {
    return date.toLocaleString("en-US", { month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short" });
}

export function isFlagged(c: Clause) {
    return c.status === "red" || c.status === "amber";
}

export function Logo() {
    return (
        <Svg viewBox="0 0 506 278" width={29} height={16}>
            <Path d="M 262 23 H 140 A 116 116 0 0 0 140 255 H 262" fill="none" stroke={C.brandDark} strokeWidth={46} />
            <Path d="M 505 23 H 309 A 116 116 0 0 0 309 255 H 482 V 160 H 410" fill="none" stroke="white" strokeWidth={64} />
            <Path d="M 505 23 H 309 A 116 116 0 0 0 309 255 H 482 V 160 H 410" fill="none" stroke={C.brand} strokeWidth={46} />
            <Polygon points="461,-2 510,-2 510,46" fill="white" />
            <Polygon points="461,0 461,44 505,44" fill="#1a8f98" />
        </Svg>
    );
}

export function Badge({ status }: { status: Status }) {
    return <Text style={[s.badge, { color: TONE[status].ink, backgroundColor: TONE[status].bg, borderColor: TONE[status].line }]}>{LABEL[status]}</Text>;
}

export function Pill({ clause }: { clause: Clause }) {
    return (
        <View style={[s.pill, { backgroundColor: TONE[clause.status].solid }]}>
            <Text style={[s.pillText, { color: "white" }]}>{clause.number}</Text>
        </View>
    );
}