import { ActionIcon, Button, Menu, Modal, Stack, Text, TextInput } from "@mantine/core";
import { useDisclosure, useLocalStorage } from "@mantine/hooks";
import { IconDeviceDesktop, IconDownload, IconPlayerPlay } from "@tabler/icons-react";
import { useTranslation } from "react-i18next";

import { clientPlaybackPath, downloadPlaylist } from "@/lib/media/external-player";

export function ExternalPlaybackMenu({ path, number }: { path: string; number: string }) {
  const { t } = useTranslation("metadata");
  const [opened, { open, close }] = useDisclosure(false);
  const [serverPrefix, setServerPrefix] = useLocalStorage({
    key: "amane-player-server-prefix",
    defaultValue: "",
  });
  const [clientPrefix, setClientPrefix] = useLocalStorage({
    key: "amane-player-client-prefix",
    defaultValue: "",
  });
  const mappedPath = clientPlaybackPath(path, serverPrefix, clientPrefix);
  return (
    <>
      <Menu withinPortal position="bottom-end">
        <Menu.Target>
          <ActionIcon
            variant="subtle"
            size="sm"
            aria-label={t("detail.localPlayback")}
            title={t("detail.localPlayback")}
          >
            <IconPlayerPlay size={16} />
          </ActionIcon>
        </Menu.Target>
        <Menu.Dropdown>
          <Menu.Item
            component="a"
            href={`potplayer://${encodeURIComponent(mappedPath ?? path)}`}
            leftSection={<IconPlayerPlay size={16} />}
          >
            {t("random.open")}
          </Menu.Item>
          <Menu.Item leftSection={<IconDeviceDesktop size={16} />} onClick={open}>
            {t("detail.localOptions")}
          </Menu.Item>
          <Menu.Item
            leftSection={<IconDownload size={16} />}
            disabled={mappedPath == null}
            onClick={() => {
              if (mappedPath != null) downloadPlaylist(mappedPath, number);
            }}
          >
            {t("random.download")}
          </Menu.Item>
        </Menu.Dropdown>
      </Menu>
      <Modal opened={opened} onClose={close} title={t("detail.localOptions")}>
        <Stack>
          <Text size="sm">{t("random.autoHint")}</Text>
          <TextInput
            label={t("random.serverPrefix")}
            value={serverPrefix}
            onChange={(event) => setServerPrefix(event.currentTarget.value)}
          />
          <TextInput
            label={t("random.clientPrefix")}
            value={clientPrefix}
            onChange={(event) => setClientPrefix(event.currentTarget.value)}
          />
          <Text size="sm" style={{ overflowWrap: "anywhere" }}>
            {mappedPath ?? path}
          </Text>
          <Button component="a" href={`potplayer://${encodeURIComponent(mappedPath ?? path)}`}>
            {t("random.open")}
          </Button>
          <Button
            variant="default"
            disabled={mappedPath == null}
            onClick={() => {
              if (mappedPath != null) downloadPlaylist(mappedPath, number);
            }}
          >
            {t("random.download")}
          </Button>
        </Stack>
      </Modal>
    </>
  );
}
