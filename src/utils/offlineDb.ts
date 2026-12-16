import {openDB} from 'idb';
import {api} from '../services/api';

const DB_NAME = 'treeguard-offline-db';
const STORE_NAME = 'pending_inspections';

export interface OfflineInspectionRecord {
  client_submission_uuid: string;
  application_id: number;
  application_code: string;
  gps_latitude: number;
  gps_longitude: number;
  gps_accuracy_meters?: number;
  species_verified: string;
  health_observations: string;
  land_observations: string;
  remarks: string;
  recommendation: 'APPROVE' | 'APPROVE_WITH_CONDITIONS' | 'REJECT' | 'CLARIFICATION';
  captured_at: string;
  photo_blobs: {name: string; type: string; data: Blob}[];
}

async function getDb() {
  return openDB(DB_NAME, 1, {
    upgrade(db) {
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        db.createObjectStore(STORE_NAME, {keyPath: 'client_submission_uuid'});
      }
    },
  });
}

export async function queueOfflineInspection(record: OfflineInspectionRecord): Promise<void> {
  const db = await getDb();
  await db.put(STORE_NAME, record);
}

export async function getPendingInspections(): Promise<OfflineInspectionRecord[]> {
  const db = await getDb();
  return db.getAll(STORE_NAME);
}

export async function removePendingInspection(uuid: string): Promise<void> {
  const db = await getDb();
  await db.delete(STORE_NAME, uuid);
}

export async function syncPendingInspections(): Promise<{synced: number; failed: number}> {
  const pending = await getPendingInspections();
  let synced = 0;
  let failed = 0;

  for (const item of pending) {
    try {
      const res = await api.post('/api/inspections', {
        application_id: item.application_id,
        client_submission_uuid: item.client_submission_uuid,
        gps_latitude: item.gps_latitude,
        gps_longitude: item.gps_longitude,
        gps_accuracy_meters: item.gps_accuracy_meters,
        species_verified: item.species_verified,
        health_observations: item.health_observations,
        land_observations: item.land_observations,
        remarks: item.remarks,
        recommendation: item.recommendation,
        captured_at: item.captured_at,
      });

      const inspectionId = res.data.id;
      for (const blobItem of item.photo_blobs) {
        const fd = new FormData();
        fd.append('file', blobItem.data, blobItem.name);
        await api.post(`/api/inspections/${inspectionId}/photos`, fd);
      }

      await removePendingInspection(item.client_submission_uuid);
      synced += 1;
    } catch {
      failed += 1;
    }
  }

  return {synced, failed};
}
