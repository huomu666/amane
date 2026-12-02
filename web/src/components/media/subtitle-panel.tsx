import {
  Alert,
  Badge,
  Button,
  Card,
  Collapse,
  Group,
  Loader,
  MultiSelect,
  Select,
  Stack,
  Text,
  Title,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { IconDownload, IconSearch, IconTrash } from "@tabler/icons-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import {
  getTaskOptions,
  listSubtitlesOptions,
  listSubtitlesQueryKey,
  searchSubtitlesOptions,
  searchSubtitlesQueryKey,
  createSubtitleTaskMutation,
  deleteSubtitleMutation,
  pairSubtitleMediaMutation,
} from "@/client/@tanstack/react-query.gen";
import type { MediaFileResponse, SavedSubtitle } from "@/client/types.gen";
import { useConfig } from "@/hooks/use-config";
import { apiFetch } from "@/lib/api-token";
import { extractErrorMessage } from "@/lib/api-error";
import { confirm } from "@/lib/confirm";

type SubtitleSource = "xunlei" | "subtitlecat";

const SOURCES: { id: SubtitleSource; name: string }[] = [
  { id: "xunlei", name: "迅雷" },
  { id: "subtitlecat", name: "SubtitleCat" },
];

function languageLabel(language: string | null | undefined, unknown: string): string {
  if (language === "zh-CN") return "简体中文";
  if (language === "zh-TW") return "繁體中文";
  if (language === "en") return "English";
  if (language === "ja") return "日本語";
  return language || unknown;
}

function SearchSource({
  metadataId,
  source,
  name,
  language,
  searchVersion,
}: {
  metadataId: number;
  source: SubtitleSource;
  name: string;
  language: string;
  searchVersion: number;
}) {
  const { t } = useTranslation(["metadata", "common", "tasks"]);
  const query = useQuery({
    ...searchSubtitlesOptions({ path: { metadata_id: metadataId }, query: { source } }),
    enabled: searchVersion > 0,
    staleTime: Infinity,
  });
  const [taskId, setTaskId] = useState<number | null>(null);
  const task = useQuery({
    ...getTaskOptions({ path: { task_id: taskId ?? 0 } }),
    enabled: taskId !== null,
    refetchInterval: (taskQuery) =>
      taskQuery.state.data?.status === "queued" || taskQuery.state.data?.status === "running"
        ? 2000
        : false,
  });
  const download = useMutation({
    ...createSubtitleTaskMutation(),
    onSuccess: (created) => {
      setTaskId(created.id);
      notifications.show({ message: t("subtitles.taskCreated"), color: "blue" });
    },
    onError: (error) =>
      notifications.show({
        message: extractErrorMessage(error, t("common:toast.operationFailed")),
        color: "red",
      }),
  });
  const rows = query.data?.filter(
    (item) =>
      language === "all" ||
      (language === "zh"
        ? item.language === "zh-CN" || item.language === "zh-TW"
        : language === "unknown"
          ? !item.language
          : item.language === language),
  );
  return (
    <Stack gap="xs">
      <Group>
        <Text fw={600} size="sm">
          {name}
        </Text>
        {query.isFetching && <Loader size="xs" />}
      </Group>
      {task.data && (
        <Text size="xs" c={task.data.status === "failed" ? "red" : "dimmed"}>
          {t("subtitles.downloadStatus")}: {t(`tasks:status.${task.data.status}`)}
        </Text>
      )}
      {query.isError && (
        <Alert color="red">
          {extractErrorMessage(query.error, t("common:toast.operationFailed"))}
          <Button size="xs" variant="subtle" onClick={() => void query.refetch()}>
            {t("subtitles.retry")}
          </Button>
        </Alert>
      )}
      {!query.isFetching && query.isSuccess && rows?.length === 0 && (
        <Text size="sm" c="dimmed">
          {t("subtitles.noCandidates")}
        </Text>
      )}
      {rows?.map((item) => (
        <Group key={item.key} justify="space-between" wrap="nowrap" align="start">
          <Stack gap={2} style={{ minWidth: 0, flex: 1 }}>
            <Text size="sm" style={{ overflowWrap: "anywhere" }}>
              {item.name}
            </Text>
            <Group gap="xs">
              <Badge size="xs" variant="light">
                {languageLabel(item.language, t("subtitles.unknownLanguage"))}
              </Badge>
              <Text size="xs" c="dimmed">
                {item.format.toUpperCase()}
                {item.duration_seconds
                  ? ` · ${Math.round(item.duration_seconds / 60)} ${t("subtitles.minutes")}`
                  : ""}
                {item.cd ? ` · CD${item.cd}` : ""}
              </Text>
            </Group>
          </Stack>
          <Button
            size="xs"
            variant="light"
            loading={download.isPending && download.variables?.body.key === item.key}
            onClick={() =>
              download.mutate({
                path: { metadata_id: metadataId },
                body: { source, key: item.key },
              })
            }
          >
            {t("subtitles.save")}
          </Button>
        </Group>
      ))}
    </Stack>
  );
}

function SavedRow({
  subtitle,
  metadataId,
  files,
}: {
  subtitle: SavedSubtitle;
  metadataId: number;
  files: MediaFileResponse[];
}) {
  const { t } = useTranslation(["metadata", "common", "tasks"]);
  const queryClient = useQueryClient();
  const [downloading, setDownloading] = useState(false);
  const invalidate = () =>
    void queryClient.invalidateQueries({
      queryKey: listSubtitlesQueryKey({ path: { metadata_id: metadataId } }),
    });
  const remove = useMutation({
    ...deleteSubtitleMutation(),
    onSuccess: invalidate,
    onError: (error) =>
      notifications.show({
        message: extractErrorMessage(error, t("common:toast.operationFailed")),
        color: "red",
      }),
  });
  const pair = useMutation({
    ...pairSubtitleMediaMutation(),
    onSuccess: invalidate,
    onError: (error) =>
      notifications.show({
        message: extractErrorMessage(error, t("common:toast.operationFailed")),
        color: "red",
      }),
  });
  async function downloadFile() {
    setDownloading(true);
    try {
      const response = await apiFetch(`/api/metadata/${metadataId}/subtitles/${subtitle.id}/file`);
      if (!response.ok) throw new Error(t("subtitles.fileUnavailable"));
      const url = URL.createObjectURL(await response.blob());
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `${subtitle.name}.${subtitle.language || "und"}.${subtitle.format}`;
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      notifications.show({
        message: extractErrorMessage(error, t("common:toast.operationFailed")),
        color: "red",
      });
    } finally {
      setDownloading(false);
    }
  }
  return (
    <Stack gap="xs">
      <Group justify="space-between" align="start">
        <Stack gap={2} style={{ minWidth: 0, flex: 1 }}>
          <Text size="sm" style={{ overflowWrap: "anywhere" }}>
            {subtitle.name}
          </Text>
          <Text size="xs" c="dimmed">
            {subtitle.source} · {languageLabel(subtitle.language, t("subtitles.unknownLanguage"))} ·{" "}
            {subtitle.format.toUpperCase()}
          </Text>
          {!subtitle.available && (
            <Text size="xs" c="red">
              {t("subtitles.fileUnavailable")}
            </Text>
          )}
        </Stack>
        <Group gap="xs">
          <Button
            variant="subtle"
            size="xs"
            leftSection={<IconDownload size={14} />}
            disabled={!subtitle.available}
            loading={downloading}
            onClick={() => void downloadFile()}
          >
            {t("subtitles.download")}
          </Button>
          <Button
            color="red"
            variant="subtle"
            size="xs"
            loading={remove.isPending}
            onClick={async () => {
              if (
                await confirm({
                  title: t("subtitles.remove"),
                  message: t("subtitles.removeConfirm"),
                  confirmLabel: t("common:actions.delete"),
                })
              )
                remove.mutate({ path: { metadata_id: metadataId, subtitle_id: subtitle.id } });
            }}
            leftSection={<IconTrash size={14} />}
          >
            {t("common:actions.delete")}
          </Button>
        </Group>
      </Group>
      {files.length > 0 && (
        <MultiSelect
          label={t("subtitles.pairMedia")}
          description={t("subtitles.pairHint")}
          size="xs"
          data={files.map((file) => ({ value: String(file.id), label: file.path }))}
          value={subtitle.media_file_ids.map(String)}
          disabled={pair.isPending}
          onChange={(values) =>
            pair.mutate({
              path: { metadata_id: metadataId, subtitle_id: subtitle.id },
              body: { media_file_ids: values.map(Number) },
            })
          }
        />
      )}
    </Stack>
  );
}

export function SubtitlePanel({
  metadataId,
  files,
}: {
  metadataId: number;
  files: MediaFileResponse[];
}) {
  const { t } = useTranslation(["metadata", "common", "tasks"]);
  const queryClient = useQueryClient();
  const { data: config } = useConfig();
  const sources = SOURCES.filter(
    (source) => config?.subtitles?.sources?.includes(source.id) ?? true,
  );
  const [opened, setOpened] = useState(false);
  const [searchVersion, setSearchVersion] = useState(0);
  const [language, setLanguage] = useState("zh");
  const saved = useQuery({
    ...listSubtitlesOptions({ path: { metadata_id: metadataId } }),
    enabled: opened,
    refetchInterval: opened ? 5000 : false,
  });
  return (
    <Card withBorder radius="md" p="md">
      <Group justify="space-between">
        <Title order={5}>{t("subtitles.title")}</Title>
        <Button variant="light" size="xs" onClick={() => setOpened(!opened)}>
          {opened ? t("subtitles.hide") : t("subtitles.open")}
        </Button>
      </Group>
      <Collapse expanded={opened}>
        <Stack gap="md" pt="md">
          <Text size="sm" c="dimmed">
            {t("subtitles.hint")}
          </Text>
          <Group align="end">
            <Select
              label={t("subtitles.language")}
              value={language}
              onChange={(value) => setLanguage(value || "zh")}
              data={[
                { value: "zh", label: t("subtitles.chinese") },
                { value: "zh-CN", label: "简体中文" },
                { value: "zh-TW", label: "繁體中文" },
                { value: "en", label: "English" },
                { value: "ja", label: "日本語" },
                { value: "all", label: t("subtitles.allLanguages") },
                { value: "unknown", label: t("subtitles.unknownLanguage") },
              ]}
            />
            <Button
              leftSection={<IconSearch size={16} />}
              onClick={() => {
                if (searchVersion > 0)
                  for (const source of sources)
                    void queryClient.invalidateQueries({
                      queryKey: searchSubtitlesQueryKey({
                        path: { metadata_id: metadataId },
                        query: { source: source.id },
                      }),
                    });
                setSearchVersion((value) => value + 1);
              }}
            >
              {t("subtitles.search")}
            </Button>
          </Group>
          {sources.map((source) => (
            <SearchSource
              key={source.id}
              metadataId={metadataId}
              source={source.id}
              name={source.name}
              language={language}
              searchVersion={opened ? searchVersion : 0}
            />
          ))}
          <Title order={6}>{t("subtitles.saved")}</Title>
          {saved.isLoading && <Loader size="sm" />}
          {saved.isError && (
            <Alert color="red">
              {extractErrorMessage(saved.error, t("common:toast.operationFailed"))}
            </Alert>
          )}
          {saved.data?.length === 0 && (
            <Text size="sm" c="dimmed">
              {t("subtitles.noSaved")}
            </Text>
          )}
          {saved.data?.map((subtitle) => (
            <SavedRow key={subtitle.id} subtitle={subtitle} metadataId={metadataId} files={files} />
          ))}
        </Stack>
      </Collapse>
    </Card>
  );
}
