import { Text, View } from "@react-pdf/renderer";
import { plural } from "../shared";
import { P } from "./parts";
import { s } from "./theme";
import Section from "./Section";

export default function CoverPage({
    reportId,
    fileName,
    pageCount,
    total,
    issues,
    details,
    contents,
}: {
    reportId: string;
    fileName: string;
    pageCount: number;
    total: number;
    issues: number;
    details: [string, string][];
    contents: { id: string; label: string }[];
}) {
    return (
        <Section name="Cover page" reportId={reportId}>
            <Text style={[s.coverFile, fileName.length > 40 ? { fontSize: 19, lineHeight: "25pt" } : {}]}>{fileName}</Text>
            <View style={s.coverMeta}>
                <Text>Lease report by ClauseGuard</Text>
                <Text>Checked against the Residential Tenancies Acts 2004 to 2022</Text>
            </View>
            <View style={s.rule} />

            <Text style={[s.h2, { marginTop: 18 }]}>Report details</Text>
            <View style={s.details}>
                <View style={s.detailCol}>
                    {details.map(([label, value]) => (
                        <View key={label}>
                            <Text style={s.detailLabel}>{label}</Text>
                            <P style={s.detailValue}>{value}</P>
                        </View>
                    ))}
                </View>
                <View style={s.sizeBox}>
                    <Text style={s.bold}>
                        {pageCount} {plural(pageCount, "page", "pages")}
                    </Text>
                    <Text style={s.bold}>{total} clauses</Text>
                    <Text style={s.bold}>
                        {issues} potential {plural(issues, "clause", "clauses")} found
                    </Text>
                </View>
            </View>

            <Text style={[s.h2, { marginTop: 26 }]}>In this report</Text>
            <View style={s.contents}>
                {contents.map((c, i) => (
                    <View key={c.id} style={s.contentsRow}>
                        <Text style={s.contentsNo}>{i + 1}</Text>
                        <Text>{c.label}</Text>
                    </View>
                ))}
            </View>

            <P style={s.disclaimer}>Not legal advice. ClauseGuard gives automated, informational analysis. For advice about your situation, contact Threshold or the Residential Tenancies Board.</P>
        </Section>
    );
}