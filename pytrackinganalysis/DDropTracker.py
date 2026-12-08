"""One fly in one tube during one DDrop Trial (ADR-0022)."""

from __future__ import annotations

import pandas as pd

from . import Tracker
from . import ddrop


class DDropTracker(Tracker.Tracker):
    """A tube's fly over one trial: the base tracker's movement measures plus
    the climbing measures of :mod:`pytrackinganalysis.ddrop`.

    The tube's fly and treatment are the trial's (``trials:``), never the
    tracking region's, and its location multipliers are the type's
    (:data:`ddrop.X_LOCATION_MULTIPLIER`, :data:`ddrop.Y_LOCATION_MULTIPLIER`):
    DTrack's ``RelY`` grows downward from the ROI's centre, so a climb is
    ``RelY`` times -1 (ADR-0025). Frames after the observation window
    (``parameters.observation_seconds``) are dropped before anything is
    computed, so every measure covers the same seconds.
    """

    speed_min_periods = 1
    #: A tube's design is its trial's, so the config lists no tubes.
    region_in_config = False

    def __init__(self, tracking_region_id, object_id, tracking_regions, counting_regions,
                 parameters, exp_design, rawdata, trial, trial_seconds=None):
        self.trial = int(trial)
        #: When the trial's recording ended (s), or None when unknown.
        self.trial_seconds = trial_seconds
        rawdata = rawdata.copy()
        rawdata['RelY'] = pd.to_numeric(rawdata['RelY'], errors='coerce')
        super().__init__(tracking_region_id, object_id, tracking_regions, counting_regions,
                         parameters, exp_design, rawdata)

        if exp_design is not None and hasattr(exp_design, 'trial_assignment'):
            treatment, fly = exp_design.trial_assignment(self.trial, tracking_region_id)
        else:
            treatment, fly = '', ddrop.default_fly(self.trial, tracking_region_id)
        self.tracking_region_design = pd.DataFrame(
            [[tracking_region_id, treatment, ddrop.X_LOCATION_MULTIPLIER,
              ddrop.Y_LOCATION_MULTIPLIER]],
            columns=['RegionName', 'Treatment', 'XLocationMultiplier', 'YLocationMultiplier'])
        self.fly = fly

        roi = self.tracking_region_roi
        if roi is None or len(roi) == 0 or pd.isna(roi['Height'].iloc[0]):
            raise ValueError(
                f"Tube {tracking_region_id} has no ROI in the workbook's ROI sheet, "
                "so its height (and every climb height) is unknown. Draw its ROI "
                "in DTrack, or leave the tube out of the recording.")
        #: The tube's height in pixels: its ROI's height.
        self.tube_height_px = float(roi['Height'].iloc[0])

    def _tracker_name(self, tracking_region_id, object_id):
        return f'{tracking_region_id}_{object_id}_trial{self.trial}'

    def calculate_minutes(self):
        super().calculate_minutes()
        observed = self.rawdata['Minutes'] * 60 < self.parameters.observation_seconds
        if not observed.any():
            raise ddrop.NothingObserved(
                f"{self.name}: no frames within the first "
                f"{self.parameters.observation_seconds:g} s")
        self.rawdata = self.rawdata[observed].copy()

    # ------------------------------------------------------------------

    def heights_px(self, data=None):
        """Height above the bottom of the tube (px), per frame of *data*."""
        data = self.rawdata if data is None else data
        return data['RelY'] * ddrop.Y_LOCATION_MULTIPLIER + self.tube_height_px / 2

    def height_trace(self):
        """``(seconds, height_mm)`` over the high-quality frames: the climb."""
        good = self.rawdata['DataQuality'] == 'High'
        data = self.rawdata[good]
        return (data['Minutes'].to_numpy() * 60,
                self.heights_px(data).to_numpy() * self.parameters.mm_per_pixel)

    def summarize(self, range_minutes=(0, 0)):
        base = super().summarize(range_minutes).drop(labels=['PercSleeping'])
        data = self.get_data_subset(range_minutes)
        p = self.parameters
        measures = ddrop.trial_measures(
            seconds=data['Minutes'].to_numpy() * 60,
            height_px=self.heights_px(data).to_numpy(),
            high_quality=(data['DataQuality'] == 'High').to_numpy(),
            tube_height_px=self.tube_height_px,
            mm_per_pixel=p.mm_per_pixel,
            speeds=data['Speed_mm_sec'].to_numpy(dtype=float) if len(data) else None,
            observation_seconds=p.observation_seconds,
            checkpoint_seconds=p.checkpoint_seconds,
            recording_seconds=self.trial_seconds,
        )
        identity = pd.Series({
            'Treatment': base['Treatment'], 'Fly': self.fly, 'Trial': self.trial,
            'Name': base['Name'], 'TrackingRegion': base['TrackingRegion'],
            'ObjectID': base['ObjectID'],
        })
        rest = base.drop(labels=[k for k in identity.index if k in base.index])
        return pd.concat([identity, pd.Series(measures), rest])

    def plot_y(self, range_minutes=(0, 0), show_light=False):
        """Height in the tube over the trial."""
        import matplotlib.pyplot as plt
        seconds, height = self.height_trace()
        plt.figure(figsize=(6, 4))
        plt.plot(seconds, height, lw=1)
        plt.ylim(0, self.tube_height_px * self.parameters.mm_per_pixel)
        plt.xlabel('Seconds')
        plt.ylabel('Height (mm)')
        plt.title(f"{self.name} — {self.get_treatment()} (fly {self.fly})")
        plt.show()

    def __str__(self):
        return (f"DDropTracker {self.name}: trial {self.trial}, fly {self.fly}, "
                f"{len(self.rawdata)} frames, tube {self.tube_height_px:g} px")
