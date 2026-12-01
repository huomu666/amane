import { Alert, Button, Group, Modal, Select, Stack, Text, TextInput } from "@mantine/core";
import { useLocalStorage } from "@mantine/hooks";
import { IconPlayerPlay, IconRefresh } from "@tabler/icons-react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { listPlaybackSourcesOptions } from "@/client/@tanstack/react-query.gen";
import { getMetadata, listMetadata } from "@/client/sdk.gen";
import type { ListMetadataData, MetadataDetailResponse } from "@/client/types.gen";
import { PlaybackPanel } from "@/components/media/playback-panel";
import { extractErrorMessage } from "@/lib/api-error";
import { clientPlaybackPath, downloadPlaylist } from "@/lib/media/external-player";

export function RandomPlayback({
  filters,
  disabled,
}: {
  filters: NonNullable<ListMetadataData["query"]>;
  disabled: boolean;
}) {
  const { t } = useTranslation("metadata");
  const [opened, setOpened] = useState(false);
  const [movie, setMovie] = useState<MetadataDetailResponse | null>(null);
  const [filePath, setFilePath] = useState<string | null>(null);
  const [mode, setMode] = useLocalStorage({ key: "amane-player-mode", defaultValue: "browser" });
  const [serverPrefix, setServerPrefix] = useLocalStorage({
    key: "amane-player-server-prefix",
    defaultValue: "",
  });
  const [clientPrefix, setClientPrefix] = useLocalStorage({
    key: "amane-player-client-prefix",
    defaultValue: "",
  });
  const sources = useQuery(listPlaybackSourcesOptions());
  const pick = useMutation({
    mutationFn: async () => {
      setMovie(null);
      setFilePath(null);
      if (mode !== "browser" && filters.has_files === false) throw new Error(t("random.empty"));
      const query = {
        ...filters,
        ...(mode !== "browser" ? { has_files: true } : {}),
        limit: 1,
        offset: 0,
      };
      const first = await listMetadata({ query, throwOnError: true });
      const total = first.data.total;
      if (total === 0) throw new Error(t("random.empty"));
      const offset = Math.floor(Math.random() * total);
      const selected =
        offset === 0
          ? first
          : await listMetadata({ query: { ...query, offset }, throwOnError: true });
      const item = selected.data.items[0];
      if (item == null) throw new Error(t("random.empty"));
      const detail = await getMetadata({ path: { metadata_id: item.id }, throwOnError: true });
      return detail.data;
    },
    onSuccess: (data) => {
      setMovie(data);
      setFilePath(data.files[0]?.path ?? null);
    },
  });
  const path = filePath == null ? null : clientPlaybackPath(filePath, serverPrefix, clientPrefix);
  return (
    <>
      <Button
        variant="default"
        leftSection={<IconPlayerPlay size={16} />}
        disabled={disabled || pick.isPending}
        onClick={() => {
          setOpened(true);
          pick.mutate();
        }}
      >
        {t("random.title")}
      </Button>
      <Modal opened={opened} onClose={() => setOpened(false)} title={t("random.title")} size="xl">
        <Stack>
          <Select
            disabled={pick.isPending}
            label={t("random.player")}
            value={mode}
            allowDeselect={false}
            onChange={(value) => {
              if (value != null) {
                setMode(value);
                setMovie(null);
              }
            }}
            data={[
              { value: "browser", label: t("random.browser") },
              { value: "potplayer", label: "PotPlayer" },
              { value: "playlist", label: t("random.playlist") },
            ]}
          />
          {mode !== "browser" && (
            <>
              <Text size="sm">
                {t(mode === "potplayer" ? "random.autoHint" : "random.nativeHint")}
              </Text>
              <details>
                <summary>{t("random.manualMapping")}</summary>
                <TextInput
                  label={t("random.serverPrefix")}
                  value={serverPrefix}
                  onChange={(e) => setServerPrefix(e.currentTarget.value)}
                />
                <TextInput
                  label={t("random.clientPrefix")}
                  value={clientPrefix}
                  onChange={(e) => setClientPrefix(e.currentTarget.value)}
                />
              </details>
            </>
          )}
          <Group justify="space-between">
            <Text>
              {movie == null ? "" : `${movie.metadata.number} · ${movie.metadata.title ?? ""}`}
            </Text>
            <Button
              leftSection={<IconRefresh size={16} />}
              loading={pick.isPending}
              onClick={() => pick.mutate()}
            >
              {t("random.next")}
            </Button>
          </Group>
          {pick.error != null && (
            <Alert color="red">{extractErrorMessage(pick.error, t("random.failed"))}</Alert>
          )}
          {movie != null && mode === "browser" && sources.data?.items?.length === 0 && (
            <Alert color="yellow">{t("random.noSources")}</Alert>
          )}
          {movie != null &&
            (mode === "browser" ? (
              <PlaybackPanel
                key={movie.metadata.id}
                metadataId={movie.metadata.id}
                autoPlay
                onNext={() => pick.mutate()}
                seekRequest={null}
                onSeekHandled={() => {}}
                onCanSeekChange={() => {}}
              />
            ) : (
              <>
                <Select
                  label={t("random.file")}
                  value={filePath}
                  onChange={setFilePath}
                  data={movie.files.map((file) => ({ value: file.path, label: file.path }))}
                />
                {path == null && mode !== "potplayer" ? (
                  <Alert color="yellow">{t("random.mappingRequired")}</Alert>
                ) : (
                  <>
                    <Text size="sm" style={{ overflowWrap: "anywhere" }}>
                      {path ?? filePath}
                    </Text>
                    {mode === "potplayer" && (
                      <Button
                        component="a"
                        href={`potplayer://${encodeURIComponent(path ?? filePath ?? "")}`}
                      >
                        {t("random.open")}
                      </Button>
                    )}
                    <Button
                      variant="default"
                      disabled={path == null}
                      onClick={() => {
                        if (path != null) downloadPlaylist(path, movie.metadata.number);
                      }}
                    >
                      {t("random.download")}
                    </Button>
                  </>
                )}
              </>
            ))}
        </Stack>
      </Modal>
    </>
  );
}
