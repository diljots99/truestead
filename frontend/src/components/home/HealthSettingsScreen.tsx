import { SettingsForm } from "@/components/health/SettingsForm";
import { HealthTabs } from "@/components/home/HomeSubTabs";
import { Alert } from "@/components/ui/Alert";
import { PageHeader, ProtoCard } from "@/components/ui/Page";
import { type Score, type Settings, dateWords } from "@/lib/health";

export interface SettingsVersion {
  version_no: number;
  effective_from: string;
  origin: string;
  note: string | null;
}

/** Home > Health score > Settings (the prototype's weights form), with the score bands and versions. */
export function HealthSettingsScreen({
  settings,
  score,
  versions,
}: {
  settings: Settings | null;
  score: Score | null;
  versions: SettingsVersion[] | null;
}) {
  return (
    <div className="space-y-4">
      <PageHeader title="Score settings" />
      <HealthTabs current="settings" />
      {settings && score ? (
        <>
          <ProtoCard title="Weights">
            <SettingsForm settings={settings} titles={Object.fromEntries(score.components.map((c) => [c.key, c.title]))} prototype />
          </ProtoCard>
          <ProtoCard title="Earlier versions">
            <ul className="text-sm">
              {(versions ?? []).map((v) => (
                <li key={v.version_no}>
                  Version {v.version_no}, from {dateWords(v.effective_from.slice(0, 10))}
                  {v.note ? `: ${v.note}` : ""}
                </li>
              ))}
            </ul>
          </ProtoCard>
        </>
      ) : (
        <Alert tone="danger" title="Couldn't load your settings">
          Try again in a moment.
        </Alert>
      )}
    </div>
  );
}
