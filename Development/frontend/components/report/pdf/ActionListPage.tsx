import { Text, View } from "@react-pdf/renderer";
import type { ActionList, ActionItem, TopAction } from "@/lib/notice-types";
import { ACTION_GROUPS, actionGroups, clauseNumber } from "@/lib/actionList";
import { P } from "./parts";
import { C, s } from "./theme";
import Section from "./Section";

function Rows({ items, tags }: { items: ActionItem[]; tags?: string[] }) {
    return (
        <View style={s.table}>
            <View style={s.th}>
                <Text style={s.cClause}>What your lease says</Text>
                <Text style={{ width: 52, textAlign: "right" }}>Clause</Text>
            </View>
            {items.map((item, i) => (
                <View key={`${clauseNumber(item.clause)}-${i}`} style={s.tr} wrap={false}>
                    <View style={s.cClause}>
                        {tags && <Text style={{ fontSize: 8, fontFamily: "Helvetica-Bold", color: C.brand, marginBottom: 2 }}>{tags[i]}</Text>}
                        <P>{item.quote}</P>
                    </View>
                    <Text style={{ width: 52, textAlign: "right", fontFamily: "Helvetica-Bold", color: C.brand }}>{clauseNumber(item.clause)}</Text>
                </View>
            ))}
        </View>
    );
}

function Heading({ title, count }: { title: string; count: number }) {
    return (
        <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 4 }} minPresenceAhead={40}>
            <Text style={{ fontFamily: "Helvetica-Bold", fontSize: 11, color: C.brandDark }}>{title}</Text>
            <Text style={{ fontSize: 8.5, color: C.mute }}>
                {count} {count === 1 ? "item" : "items"}
            </Text>
        </View>
    );
}

export default function ActionListPage({ reportId, actionList, topActions }: { reportId: string; actionList: ActionList; topActions?: TopAction[] | null }) {
    const groups = actionGroups(actionList);
    const top = topActions ?? [];

    return (
        <Section name="Action list" reportId={reportId}>
            <View>
                <Text style={[s.h2, s.first]}>Your action list</Text>
                <P style={s.intro}>Built from your lease using fixed rules. No AI reads your lease for this.</P>
            </View>
            {groups.length === 0 && <P style={s.note}>We couldn't find any actions in this lease.</P>}
            {top.length > 0 && (
                <View style={{ marginBottom: 18 }}>
                    <Heading title="Most important" count={top.length} />
                    <Rows items={top} tags={top.map((t) => ACTION_GROUPS.find((g) => g.key === t.group)?.label ?? "")} />
                </View>
            )}
            {groups.map((group) => (
                <View key={group.key} style={{ marginBottom: 14 }}>
                    <Heading title={group.label} count={group.items.length} />
                    <Rows items={group.items} />
                </View>
            ))}
        </Section>
    );
}
